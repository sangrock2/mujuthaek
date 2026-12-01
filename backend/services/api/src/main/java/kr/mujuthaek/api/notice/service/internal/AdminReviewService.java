package kr.mujuthaek.api.notice.service.internal;

import kr.mujuthaek.api.notice.service.internal.constants.AdminReviewJsonFields;
import static kr.mujuthaek.api.notice.service.internal.constants.AdminReviewJsonFields.*;

import kr.mujuthaek.api.notice.service.internal.constants.AdminReviewMessages;
import kr.mujuthaek.api.notice.mapper.constants.NoticeJsonFields;
import java.time.*;
import java.time.format.DateTimeParseException;
import java.util.*;
import java.util.stream.Stream;
import kr.mujuthaek.api.common.cache.RecentCache;
import kr.mujuthaek.api.common.exception.*;
import kr.mujuthaek.api.notice.client.ExtractionReviewClient;
import kr.mujuthaek.api.notice.domain.review.*;
import kr.mujuthaek.api.notice.dto.request.AdminReviewDecisionRequest;
import kr.mujuthaek.api.notice.dto.request.AdminReviewDecisionRequest.FieldEdit;
import kr.mujuthaek.api.notice.dto.response.*;
import kr.mujuthaek.api.notice.dto.response.AdminReviewDetailResponse.*;
import kr.mujuthaek.api.notice.dto.response.AdminReviewListResponse.Item;
import kr.mujuthaek.api.notice.dto.response.AdminReviewStatsResponse.Window;
import kr.mujuthaek.api.notice.repository.NoticeQueries;
import kr.mujuthaek.api.notice.service.internal.cursor.ReviewQueueCursor;
import lombok.*;
import org.springframework.stereotype.Service;
import tools.jackson.databind.JsonNode;

// 관리자 검수 화면용으로 추출 검수 API 응답을 옮겨요. 이 서버에는 검수 데이터를 저장하지 않아요(추출 서비스 DB가 원본)
// <p>사유 묶음은 작업 상태로 정해요: IN_REVIEW(아직 발행 안 함) → MUST, PARTIAL(발행했고 일부 칸 보류) → CHECK,
// INTAKE_REVIEW(원본 자료끼리 맞지 않아 추출 안 함) → FORMAT
// <p>신뢰도 숫자는 만들지 않아요. 확인할 칸은 추출 결과의 검증 이슈(quality.reviewIssues)와 보류 칸(quality.heldItems)에서 모으고, 이유는
// 그 이슈 설명을 그대로 보여줘요
@Service
public class AdminReviewService {

  public static final List<String> REASONS = Arrays.stream(ReviewQueueReason.values()).map(Enum::name).toList();

  private static final int MAX_FIELDS = 100;
  private static final String HELD_FIELD_STATUS = "HELD";
  private static final String CHECK_FIELD_STATUS = "CHECK";
  private static final ZoneId SEOUL = ZoneId.of("Asia/Seoul");

  // 마감이 가까운 검수 대기는 1분 동안 다시 써요. 대기 목록을 통째로 받아 건마다 마감일을 읽는 무거운 조회라 관리자 개요를 열 때마다 돌리면 추출 DB가
  // 포화돼요(2026-10-29 부하 시험). 검수를 처리하면 바로 비워요
  static final Duration URGENT_TTL = Duration.ofMinutes(1);

  // 검수 대기열 첫 페이지는 5초 동안 다시 써요. 관리자 여럿이 검수 화면을 열 때마다 추출 DB에 같은 첫 페이지를 묻지 않게 해요. 검수 결정을 저장하면 바로 비워요
  static final Duration QUEUE_FIRST_PAGE_TTL = Duration.ofSeconds(5);

  // 대기 건수(사이드바·개요)도 5초 동안 다시 써요. 관리자 화면마다 부르는 숫자라 추출 서비스 호출 중 가장 많았어요(2026-10-30 부하 시험 1만여 번). 이 서버에서 공고 검수를 처리하면 바로 비워요
  static final Duration COUNTS_TTL = Duration.ofSeconds(5);

  private final ExtractionReviewClient client;
  private final NoticeQueries noticeQueries;
  private final Clock clock;

  // 마감 기준일(오늘+days)별 결과. 날짜가 키라 자정이 지나면 새로 계산해요
  private final RecentCache<LocalDate, List<Item>> urgentCache;

  // 커서 없는 첫 페이지를 (종류·묶음·크기)별로
  private final RecentCache<QueueKey, AdminReviewQueueResponse> queueFirstPageCache;

  private record QueueKey(List<ReviewQueueKind> kinds, ReviewQueueReason reason, int size) {}

  // 키가 하나뿐인 캐시라 키는 늘 true예요
  private final RecentCache<Boolean, AdminReviewCountsResponse> countsCache;

  public AdminReviewService(ExtractionReviewClient client, Clock clock, NoticeQueries noticeQueries) {
    this.client = client;
    this.clock = clock;
    this.noticeQueries = noticeQueries;
    this.urgentCache = new RecentCache<>(URGENT_TTL, clock, this::urgentNow);
    this.countsCache = new RecentCache<>(COUNTS_TTL, clock, k -> countsNow());

    this.queueFirstPageCache = new RecentCache<>(
        QUEUE_FIRST_PAGE_TTL,
        clock,
        k -> queuePage(k.kinds(), k.reason(), ReviewQueueCursor.decode(null), k.size())
    );
  }

  public void clearQueueCache() {
    queueFirstPageCache.clear();
  }

  // 마감이 가까운 검수 대기 (관리자 개요의 「지금 처리할 일」): 신청 마감이 오늘(한국 시간)부터 days일 안이거나 이미 지난 대기 건, 마감이 이른 것부터. 아직 발행
  // 전(MUST)이면 사용자에게 안 보이는 공고예요. 1분 안이면 지난 결과를 써요({@link #URGENT_TTL})
  public List<Item> urgent(int days) {
    if (days < 0 || days > 30) {
      throw new CustomException(ErrorCode.VALIDATION_FAILED, AdminReviewMessages.INVALID_URGENT_DAYS);
    }

    return urgentCache.get(LocalDate.now(clock.withZone(SEOUL)).plusDays(days));
  }

  private List<Item> urgentNow(LocalDate limit) {
    JsonNode page = client.activePendingDocuments(noticeQueries.publishedHousingReviewStates());

    return items(page == null ? null : page.get(ITEMS_KEY)).stream()
        .filter(i -> i.applyEndsOn() != null && !i.applyEndsOn().isAfter(limit))
        .sorted(Comparator.comparing(Item::applyEndsOn))
        .toList();
  }

  // 대기열 한 페이지 최대 건수
  public static final int QUEUE_MAX_SIZE = 100;

  private static final Comparator<AdminReviewQueueResponse.Item> QUEUE_ORDER = Comparator.comparing(
      AdminReviewQueueResponse.Item::queuedAt,
      Comparator.nullsLast(Comparator.naturalOrder())
  ).thenComparing(AdminReviewQueueResponse.Item::kind)
      .thenComparing(AdminReviewQueueResponse.Item::id);

  // 검수 대기열 한 페이지 (관리자 검수 무한 스크롤, 2026-10-29): 공고·혜택 검수를 들어온 시각 순으로 섞어 size건. 쪽마다 size건씩 받아 섞고, 보낸
  // 건까지를 쪽마다 커서에 적어요(못 보낸 건은 다음 페이지에 다시 받아요). reason이 FORMAT이면 혜택은 없고, MUST면 혜택은 정책 제보로 다시 연 건만이에요
  // @param kinds 보여 줄 종류 NOTICE·BENEFIT를 쉼표로 (null이면 둘 다). 종류마다 권한이 달라 보안 설정이 이 값으로 권한을 봐요
  public AdminReviewQueueResponse queue(String kinds, String reason, String cursor, int size) {
    ReviewQueueReason queueReason = ReviewQueueReason.fromCode(reason);

    if (reason != null && queueReason == null) {
      throw new CustomException(ErrorCode.VALIDATION_FAILED, AdminReviewMessages.INVALID_QUEUE_REASON);
    }

    if (size < 1 || size > QUEUE_MAX_SIZE) {
      throw new CustomException(ErrorCode.VALIDATION_FAILED, AdminReviewMessages.invalidQueueSize(QUEUE_MAX_SIZE));
    }

    List<ReviewQueueKind> wanted = kinds == null || kinds.isBlank()
        ? List.of(ReviewQueueKind.values())
        : Arrays.stream(kinds.split(","))
        .map(String::trim)
        .map(ReviewQueueKind::fromCode)
        .toList();

    if (wanted.isEmpty() || wanted.stream().anyMatch(Objects::isNull)) {
      throw new CustomException(ErrorCode.VALIDATION_FAILED, AdminReviewMessages.INVALID_QUEUE_KINDS);
    }

    if (cursor == null || cursor.isBlank()) {
      return queueFirstPageCache.get(
          new QueueKey(wanted.stream()
              .sorted()
              .distinct()
              .toList(), queueReason, size
          )
      );
    }

    return queuePage(wanted, queueReason, ReviewQueueCursor.decode(cursor), size);
  }

  private AdminReviewQueueResponse queuePage(List<ReviewQueueKind> wanted, ReviewQueueReason reason, ReviewQueueCursor at, int size) {
    boolean withNotices = wanted.contains(ReviewQueueKind.NOTICE);
    boolean withBenefits = wanted.contains(ReviewQueueKind.BENEFIT) && reason != ReviewQueueReason.FORMAT;
    Boolean reported = reason == null ? null : reason == ReviewQueueReason.MUST;

    JsonNode notices = !withNotices || at.notice().done()
        ? null
        : client.reviewPage(reason == null ? null : reason.name(), at.notice().after(), size, noticeQueries.publishedHousingReviewStates());

    JsonNode benefits = !withBenefits || at.benefit().done()
        ? null
        : client.benefitReviewPage(reported, at.benefit().after(), size);

    List<AdminReviewQueueResponse.Item> fetchedNotices = noticeQueueItems(notices);
    List<AdminReviewQueueResponse.Item> fetchedBenefits = benefitQueueItems(benefits);

    List<AdminReviewQueueResponse.Item> sent = Stream.concat(fetchedNotices.stream(), fetchedBenefits.stream())
        .sorted(QUEUE_ORDER)
        .limit(size)
        .toList();

    ReviewQueueCursor.Side nextNotice = withNotices
        ? nextSide(at.notice(), notices, fetchedNotices, sent)
        : ReviewQueueCursor.Side.DONE;

    ReviewQueueCursor.Side nextBenefit = withBenefits
        ? nextSide(at.benefit(), benefits, fetchedBenefits, sent)
        : ReviewQueueCursor.Side.DONE;

    String next = nextNotice.done() && nextBenefit.done()
        ? null
        : new ReviewQueueCursor(nextNotice, nextBenefit).encode();

    int total = ExtractionReviewClient.total(notices) + ExtractionReviewClient.total(benefits);

    return new AdminReviewQueueResponse(total, sent, next);
  }

  // 한 쪽의 다음 위치: 받은 것을 다 보냈고 검수 API도 더 없다고 하면 끝, 아니면 이번에 보낸 마지막 건 다음부터
  private static ReviewQueueCursor.Side nextSide(ReviewQueueCursor.Side side, JsonNode page, List<AdminReviewQueueResponse.Item> fetched, List<AdminReviewQueueResponse.Item> sent) {
    if (side.done()) {
      return side;
    }

    List<AdminReviewQueueResponse.Item> mine = sent.stream().filter(fetched::contains).toList();
    boolean more = mine.size() < fetched.size() || (page != null && page.path("hasMore").asBoolean(false));

    if (!more) {
      return ReviewQueueCursor.Side.DONE;
    }

    if (mine.isEmpty()) {
      return side;
    }

    AdminReviewQueueResponse.Item last = mine.getLast();

    return new ReviewQueueCursor.Side(new ExtractionReviewClient.After(last.queuedAt().toInstant(), last.id()), false);
  }

  private static List<AdminReviewQueueResponse.Item> noticeQueueItems(JsonNode page) {
    JsonNode rows = page == null ? null : page.get(ITEMS_KEY);

    if (rows == null || !rows.isArray()) {
      return List.of();
    }

    List<AdminReviewQueueResponse.Item> out = new ArrayList<>();

    for (JsonNode row : rows) {
      List<AdminReviewQueueResponse.Member> members = new ArrayList<>();

      for (JsonNode member : row.path("members")) {
        members.add(new AdminReviewQueueResponse.Member(
            text(member.path(JOB_ID_KEY)),
            reason(text(member.path(JOB_STATUS_KEY))).name(),
            text(member.path(TITLE_KEY)),
            integer(member.path(RAW_VERSION_KEY)),
            text(member.path("sourceKind"))
        ));
      }

      ReviewQueueReason reason = reason(text(row.path(JOB_STATUS_KEY)));

      if (members.stream().anyMatch(member -> ReviewQueueReason.MUST.name().equals(member.reason()))) {
        reason = ReviewQueueReason.MUST;
      } else if (members.stream().anyMatch(member -> ReviewQueueReason.FORMAT.name().equals(member.reason()))) {
        reason = ReviewQueueReason.FORMAT;
      }

      String title = text(row.path(TITLE_KEY));

      out.add(new AdminReviewQueueResponse.Item(
          ReviewQueueKind.NOTICE.name(),
          text(row.path(JOB_ID_KEY)),
          reason.name(),
          title != null ? title : text(row.path(SOURCE_TITLE_KEY)),
          text(row.path(SOURCE_CODE_KEY)),
          integer(row.path(RAW_VERSION_KEY)),
          time(row.path(QUEUED_AT_KEY)),
          text(row.path("noticeGroupId")),
          members
      ));
    }

    return out;
  }

  // 혜택 검수는 정책 제보로 다시 연 건(reported)이 MUST, 그 밖은 CHECK예요(화면의 혜택 사유와 같아요)
  private static List<AdminReviewQueueResponse.Item> benefitQueueItems(JsonNode page) {
    JsonNode rows = page == null ? null : page.get(ITEMS_KEY);
    List<AdminReviewQueueResponse.Item> out = new ArrayList<>();

    if (rows == null || !rows.isArray()) {
      return out;
    }

    for (JsonNode row : rows) {
      out.add(new AdminReviewQueueResponse.Item(
          ReviewQueueKind.BENEFIT.name(),
          text(row.path("reviewId")),
          (row.path("reported").asBoolean(false) ? ReviewQueueReason.MUST : ReviewQueueReason.CHECK).name(),
          text(row.path(TITLE_KEY)),
          text(row.path(SOURCE_CODE_KEY)),
          integer(row.path(RAW_VERSION_KEY)),
          time(row.path(QUEUED_AT_KEY)),
          null,
          List.of()
      ));
    }

    return out;
  }

  // 대기 건수와 가장 오래된 것. 5초 안이면 지난 결과를 써요({@link #COUNTS_TTL})
  public AdminReviewCountsResponse counts() {
    return countsCache.get(Boolean.TRUE);
  }

  // 목록은 오래된 것부터라 한 건만 받아요(건수는 total)
  private AdminReviewCountsResponse countsNow() {
    JsonNode page = client.pendingHead(noticeQueries.publishedHousingReviewStates());
    List<Item> all = items(page == null ? null : page.get(ITEMS_KEY));

    OffsetDateTime oldest = all.stream()
        .map(Item::receivedAt)
        .filter(Objects::nonNull)
        .min(Comparator.naturalOrder())
        .orElse(null);

    return new AdminReviewCountsResponse(ExtractionReviewClient.total(page), oldest);
  }

  // 처리 통계. days는 1~90
  public AdminReviewStatsResponse stats(int days) {
    if (days < 1 || days > 90) {
      throw new CustomException(ErrorCode.VALIDATION_FAILED, AdminReviewMessages.INVALID_STATS_DAYS);
    }

    JsonNode body = client.stats(days);

    return new AdminReviewStatsResponse(
        days,
        window(body == null ? null : body.path("recent")),
        window(body == null ? null : body.path("today"))
    );
  }

  // 추출 과정(관리자 「추출 과정 보기」). 추출 서비스가 화면용으로 줄인 요약(trace_view.py)을 그대로 넘겨요: 담당·도구 이름이 추출 서비스 안의 이름이라
  // 여기서 다시 모양을 정하면 추출 쪽이 바뀔 때마다 두 곳을 고쳐야 해서요. 원문 공고 내용만 있고 사용자 정보는 없어요
  public JsonNode trace(String id) {
    JsonNode body = client.trace(id);

    if (body == null || body.isNull()) {
      throw new CustomException(ErrorCode.NOTICE_REVIEW_NOT_FOUND);
    }

    return body;
  }

  public AdminReviewDetailResponse detail(String id) {
    JsonNode item = client.detail(id);

    if (item == null) {
      throw new CustomException(ErrorCode.NOTICE_REVIEW_NOT_FOUND);
    }

    JsonNode candidate = item.path("candidate");
    JsonNode raw = item.path(RAW_EVENT_KEY).path("payload");
    String title = text(candidate.path("notice").path(TITLE_KEY));

    if (title == null) {
      title = text(raw.path(TITLE_KEY));
    }

    OffsetDateTime received = time(item.path(QUEUED_AT_KEY));

    if (received == null) {
      received = time(item.path(RAW_EVENT_KEY).path("occurredAt"));
    }

    String status = text(item.path(REVIEW_STATUS_KEY));
    ReviewQueueStatus queueStatus = ReviewQueueStatus.fromCode(status);
    String decidedBy = text(item.path(DECIDED_BY_KEY));
    List<Edit> edits = edits(item.path(EDITS_KEY));
    List<LogEntry> log = new ArrayList<>();

    for (JsonNode past : item.path("history")) {
      OffsetDateTime pastDecided = time(past.path(DECIDED_AT_KEY));
      String pastStatus = text(past.path(REVIEW_STATUS_KEY));

      if (pastDecided != null && pastStatus != null) {
        String who = text(past.path(DECIDED_BY_KEY));

        log.add(new LogEntry(
            pastDecided,
            AdminReviewMessages.reviewer(who),
            decisionText(
                ReviewQueueStatus.fromCode(pastStatus), pastStatus, past.path(EDITED_KEY).asBoolean(false), past.path(EDITS_KEY).size()
            )
        ));
      }

      OffsetDateTime reopened = time(past.path("reopenedAt"));

      if (reopened != null) {
        String who = text(past.path("reopenedBy"));
        String why = text(past.path("reopenNote"));

        log.add(new LogEntry(reopened, AdminReviewMessages.reviewer(who), AdminReviewMessages.reopened(why)));
      }
    }

    if (received != null) {
      log.add(new LogEntry(received, AdminReviewMessages.SYSTEM_ACTOR, AdminReviewMessages.QUEUED));
    }

    OffsetDateTime decided = time(item.path(DECIDED_AT_KEY));

    if (decided != null && status != null && queueStatus != ReviewQueueStatus.PENDING) {
      String who = queueStatus == ReviewQueueStatus.SUPERSEDED ? AdminReviewMessages.SYSTEM_ACTOR : AdminReviewMessages.reviewer(decidedBy);

      log.add(new LogEntry(decided, who, decisionText(queueStatus, status, item.path(EDITED_KEY).asBoolean(false), edits.size())));
    }

    Map<String, Source> evidence = evidence(candidate.path(NoticeJsonFields.EVIDENCE));
    List<Field> fields = fields(candidate, evidence);
    Set<String> used = new LinkedHashSet<>();
    fields.forEach(f -> used.addAll(f.sourceIds()));

    List<Source> sources = used.stream()
        .map(evidence::get)
        .filter(Objects::nonNull)
        .sorted(Comparator.comparing(Source::page, Comparator.nullsLast(Comparator.naturalOrder())))
        .toList();

    return new AdminReviewDetailResponse(
        id,
        reason(text(item.path(JOB_STATUS_KEY))).name(),
        status,
        title,
        text(raw.path("field")),
        text(raw.path("provider")),
        text(raw.path(SOURCE_CODE_KEY)),
        integer(raw.path("version")),
        text(item.path("rawPostId")),
        text(raw.path("detailUrl")),
        received,
        issues(item.path(REASONS_KEY)),
        fields,
        sources,
        text(item.path("note")),
        decidedBy,
        edits,
        impact(status, text(item.path(JOB_STATUS_KEY)), candidate, fields),
        log
    );
  }

  // 승인 영향 안내. 대기 중일 때만
  static String impact(String status, String jobStatus, JsonNode candidate, List<Field> fields) {
    if (!ReviewQueueStatus.PENDING.name().equals(status)) {
      return null;
    }

    if (candidate == null || candidate.isMissingNode() || candidate.isNull()) {
      return AdminReviewMessages.APPROVAL_WITHOUT_CANDIDATE;
    }

    long held = fields.stream().filter(f -> HELD_FIELD_STATUS.equals(f.status())).count();
    ReviewJobStatus job = ReviewJobStatus.fromCode(jobStatus);

    if (job == ReviewJobStatus.APPROVED || job == ReviewJobStatus.COMPLETED) {
      // 이미 공개된 공고: 제보로 다시 연 건이거나, 값을 버리거나 바꾼 표시가 있어 공개한 채 올라온 건(2026-10-26 공통 검사)
      return AdminReviewMessages.APPROVAL_REPUBLISH_AND_RECALCULATE;
    }

    if (job == ReviewJobStatus.PARTIAL) {
      return held > 0 ? AdminReviewMessages.approvalReleasesHeldFields(held) : AdminReviewMessages.APPROVAL_REPUBLISH_REVIEWED;
    }

    return AdminReviewMessages.APPROVAL_FIRST_PUBLICATION;
  }

  // 승인. edits가 있으면 그 칸만 고쳐서 승인해요(검수 API가 계약 형식을 다시 검사해요)
  // @param reviewer 처리 기록에 남길 검수자 (로그인 계정 ID)
  public AdminReviewDecisionResponse approve(String id, AdminReviewDecisionRequest request, String reviewer) {
    List<Map<String, Object>> edits = new ArrayList<>();

    if (request != null && request.edits() != null) {
      for (FieldEdit edit : request.edits()) {
        Map<String, Object> one = new LinkedHashMap<>();

        one.put(PATH_KEY, edit.path());
        one.put("value", edit.value());
        edits.add(one);
      }
    }

    JsonNode decision = client.approve(id, request == null ? null : blankToNull(request.note()), reviewer, edits);
    urgentCache.clear();
    queueFirstPageCache.clear();
    countsCache.clear();

    return new AdminReviewDecisionResponse(id, ReviewQueueStatus.APPROVED.name(), decision == null ? null : text(decision.path("eventId")));
  }

  // 반려. 사유가 있으면 메모 앞에 [사유]로 붙여 남겨요(검수 API는 메모 칸 하나만 있어요)
  public AdminReviewDecisionResponse reject(String id, AdminReviewDecisionRequest request, String reviewer) {
    client.reject(id, rejectNote(request), reviewer);
    urgentCache.clear();
    queueFirstPageCache.clear();
    countsCache.clear();

    return new AdminReviewDecisionResponse(id, ReviewQueueStatus.REJECTED.name(), null);
  }

  static String rejectNote(AdminReviewDecisionRequest request) {
    if (request == null) {
      return null;
    }

    String note = blankToNull(request.note());

    if (request.reason() == null) {
      return note;
    }

    String head = "[" + request.reason().label() + "]";

    return note == null ? head : head + " " + note;
  }

  private static ReviewQueueReason reason(String jobStatus) {
    return switch (ReviewJobStatus.fromCode(jobStatus)) {
      case IN_REVIEW -> ReviewQueueReason.MUST;
      case INTAKE_REVIEW -> ReviewQueueReason.FORMAT;
      case APPROVED, COMPLETED, PARTIAL, UNKNOWN -> ReviewQueueReason.CHECK;
    };
  }

  // 검수 API의 사유는 「코드 /칸」 글자(또는 코드만). 같은 것은 한 번만
  static List<Issue> issues(JsonNode reasons) {
    List<Issue> out = new ArrayList<>();

    if (reasons == null || !reasons.isArray()) {
      return out;
    }

    for (JsonNode reason : reasons) {
      Issue issue;

      if (reason.isObject()) {
        issue = new Issue(text(reason.path(CODE_KEY)), text(reason.path(TARGET_KEY)));
      } else {
        String value = reason.asString("").trim();
        int space = value.indexOf(' ');

        issue = space < 0
            ? new Issue(value, null)
            : new Issue(value.substring(0, space), value.substring(space + 1).trim());
      }

      if (issue.code() != null && !issue.code().isEmpty() && !out.contains(issue)) {
        out.add(issue);
      }
    }

    return out;
  }

  // 확인할 칸: 보류 칸(HELD)을 먼저, 그다음 검증 이슈가 가리키는 칸(CHECK). 같은 칸의 이유는 합쳐요. 공고 바깥 기록(quality 등)을 가리키는 이슈는 빼요
  static List<Field> fields(JsonNode candidate, Map<String, Source> evidence) {
    Map<String, FieldBuilder> byPath = new LinkedHashMap<>();
    JsonNode quality = candidate.path(NoticeJsonFields.QUALITY);

    for (JsonNode held : quality.path(NoticeJsonFields.HELD_ITEMS)) {
      FieldBuilder field = builder(byPath, candidate, text(held.path(TARGET_KEY)));

      if (field != null) {
        field.held = true;
        add(field.reasons, text(held.path(DESCRIPTION_KEY)));
        held.path("codes").forEach(code -> add(field.codes, code.asString(null)));
      }
    }

    for (JsonNode issue : quality.path(NoticeJsonFields.REVIEW_ISSUES)) {
      FieldBuilder field = builder(byPath, candidate, text(issue.path(TARGET_KEY)));

      if (field != null) {
        add(field.reasons, text(issue.path(DESCRIPTION_KEY)));
        add(field.codes, text(issue.path(CODE_KEY)));
      }
    }

    // 보류된 섹션 안의 칸에 붙은 이슈는 섹션이 보류됐으니 HELD로 보여 줘요
    for (FieldBuilder field : byPath.values()) {
      for (FieldBuilder other : byPath.values()) {
        if (other.held && field.path.startsWith(other.path + "/")) {
          field.held = true;
        }
      }
    }

    return byPath.values().stream()
        .sorted(Comparator.comparing((FieldBuilder f) -> !f.held))
        .limit(MAX_FIELDS)
        .map(f -> f.build(candidate, evidence))
        .toList();
  }

  private static FieldBuilder builder(Map<String, FieldBuilder> byPath, JsonNode candidate, String path) {
    if (path == null || !path.startsWith("/")) {
      return null;
    }

    String root = path.substring(1).split("/", 2)[0];
    ReviewSection section = ReviewSection.fromKey(root);

    if (section == null || candidate.at(path).isMissingNode()) {
      return null;
    }

    return byPath.computeIfAbsent(path, key -> new FieldBuilder(key, section));
  }

  @RequiredArgsConstructor(access = AccessLevel.PACKAGE)
  private static final class FieldBuilder {
    final String path;
    final ReviewSection section;
    final List<String> reasons = new ArrayList<>();
    final List<String> codes = new ArrayList<>();

    boolean held;

    Field build(JsonNode candidate, Map<String, Source> evidence) {
      String[] tokens = path.substring(1).split("/");
      String sectionLabel = section.label();
      JsonNode node = candidate.at(path);

      JsonNode owner = tokens.length >= 2 && tokens[1].matches("\\d+")
          ? candidate.at("/" + tokens[0] + "/" + tokens[1])
          : candidate.path(tokens[0]);

      String label = sectionLabel;
      String ownerLabel = owner.isObject() ? labelOf(owner) : null;

      if (ownerLabel != null) {
        label = sectionLabel + " · " + ownerLabel;
      }

      if (tokens.length > 2) {
        label = label + " · " + String.join(".", Arrays.copyOfRange(tokens, 2, tokens.length));
      }

      boolean scalar = node.isValueNode() || node.isNull();
      List<String> sourceIds = new ArrayList<>();

      for (JsonNode id : owner.path("evidenceIds")) {
        String value = id.asString(null);

        if (value != null && evidence.containsKey(value)) {
          sourceIds.add(value);
        }
      }

      return new Field(
          path,
          sectionLabel,
          label,
          held ? HELD_FIELD_STATUS : CHECK_FIELD_STATUS,
          scalar ? node : null,
          display(node),
          scalar,
          List.copyOf(reasons),
          List.copyOf(codes),
          sourceIds
      );
    }
  }

  private static String labelOf(JsonNode item) {
    for (String key : LABEL_KEYS) {
      String value = text(item.path(key));

      if (value != null && !value.isBlank()) {
        return shorten(value, 60);
      }
    }

    return null;
  }

  private static String display(JsonNode node) {
    if (node.isNull()) {
      return AdminReviewMessages.EMPTY_FIELD;
    }

    if (node.isValueNode()) {
      return shorten(node.asString(), 200);
    }

    if (node.isArray()) {
      return AdminReviewMessages.itemCount(node.size());
    }

    String label = labelOf(node);

    return label != null ? label : "";
  }

  private static Map<String, Source> evidence(JsonNode list) {
    Map<String, Source> out = new LinkedHashMap<>();

    for (JsonNode ev : list) {
      String id = text(ev.path("id"));

      if (id != null) {
        out.put(id, new Source(id, integer(ev.path("locator").path("page")), shorten(text(ev.path("quote")), 500)));
      }
    }

    return out;
  }

  private static List<Edit> edits(JsonNode list) {
    List<Edit> out = new ArrayList<>();

    for (JsonNode edit : list) {
      out.add(new Edit(text(edit.path(PATH_KEY)), edit.path("before"), edit.path("after")));
    }

    return out;
  }

  private static Window window(JsonNode node) {
    if (node == null || node.isMissingNode()) {
      return new Window(0, 0, 0, null, null, null, null);
    }

    int approved = node.path("approved").asInt(0);
    int edited = node.path("editedApproved").asInt(0);
    int rejected = node.path("rejected").asInt(0);
    int total = approved + edited + rejected;

    return new Window(
        approved,
        edited,
        rejected,
        rate(approved, total),
        rate(edited, total),
        rate(rejected, total),
        integer(node.path("medianMinutes"))
    );
  }

  private static Integer rate(int part, int total) {
    return total == 0 ? null : Math.round(part * 100f / total);
  }

  private static void add(List<String> list, String value) {
    if (value != null && !value.isBlank() && !list.contains(value)) {
      list.add(value);
    }
  }

  private static List<Item> items(JsonNode list) {
    List<Item> out = new ArrayList<>();

    if (list == null || !list.isArray()) {
      return out;
    }

    for (JsonNode row : list) {
      String title = text(row.path(TITLE_KEY));

      out.add(new Item(
          text(row.path(JOB_ID_KEY)),
          reason(text(row.path(JOB_STATUS_KEY))).name(),
          title != null ? title : text(row.path(SOURCE_TITLE_KEY)),
          text(row.path(SOURCE_CODE_KEY)),
          integer(row.path(RAW_VERSION_KEY)),
          time(row.path(QUEUED_AT_KEY)),
          issues(row.path(REASONS_KEY)).size(),
          date(row.path("applyEndsOn"))
      ));
    }

    return out;
  }

  private static String decisionText(ReviewQueueStatus status, String rawStatus, boolean edited, int editCount) {
    return switch (status) {
      case APPROVED -> AdminReviewMessages.approved(edited, editCount);
      case REJECTED -> AdminReviewMessages.REJECTED;
      case SUPERSEDED -> AdminReviewMessages.SUPERSEDED;
      case PENDING, UNKNOWN -> rawStatus;
    };
  }

  private static String shorten(String value, int max) {
    if (value == null) {
      return null;
    }

    String one = value.replaceAll("\\s+", " ").trim();

    return one.length() <= max ? one : one.substring(0, max) + "…";
  }

  private static String text(JsonNode node) {
    return node == null || node.isMissingNode() || node.isNull() ? null : node.asString();
  }

  private static LocalDate date(JsonNode node) {
    String value = text(node);

    if (value == null || value.length() < 10) {
      return null;
    }

    try {
      return LocalDate.parse(value.substring(0, 10));
    } catch (DateTimeParseException e) {
      return null;
    }
  }

  private static Integer integer(JsonNode node) {
    return node == null || !node.isNumber() ? null : node.asInt();
  }

  // 검수 API 시각: ISO(2026-10-25T02:33:00+00:00) 또는 파이썬 str(2026-10-25 02:33:00.1+00:00)
  static OffsetDateTime time(JsonNode node) {
    String value = text(node);

    if (value == null || value.isBlank()) {
      return null;
    }

    try {
      return OffsetDateTime.parse(value.trim().replaceFirst(" ", "T"));
    } catch (DateTimeParseException e) {
      return null;
    }
  }

  private static String blankToNull(String value) {
    return value == null || value.isBlank() ? null : value.trim();
  }
}
