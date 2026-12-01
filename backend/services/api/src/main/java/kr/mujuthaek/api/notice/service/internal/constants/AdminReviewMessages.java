package kr.mujuthaek.api.notice.service.internal.constants;

public final class AdminReviewMessages {

  public static final String INVALID_URGENT_DAYS = "days는 0~30 사이예요";
  public static final String INVALID_STATS_DAYS = "days는 1~90 사이예요";
  public static final String INVALID_QUEUE_REASON = "reason은 MUST·CHECK·FORMAT 중 하나예요";
  public static final String INVALID_QUEUE_KINDS = "kinds는 NOTICE·BENEFIT 중에서 골라요";

  public static final String SYSTEM_ACTOR = "시스템";
  public static final String QUEUED = "검수 대기열에 추가";
  public static final String REJECTED = "반려";
  public static final String SUPERSEDED = "같은 공고의 새 버전이 발행되어 대체됨";
  public static final String EMPTY_FIELD = "(비어 있음)";

  public static final String APPROVAL_WITHOUT_CANDIDATE = "추출 결과가 없어 승인할 수 없어요. 원본 자료를 고친 뒤 다시 처리해야 해요.";
  public static final String APPROVAL_REPUBLISH_AND_RECALCULATE = "이미 사용자에게 보이는 공고예요. 승인하면 고친 값으로 다시 발행되고 판정이 다시 계산돼요.";
  public static final String APPROVAL_REPUBLISH_REVIEWED = "이미 사용자에게 보이는 공고예요. 승인하면 검수자가 확인한 결과로 다시 발행돼요.";
  public static final String APPROVAL_FIRST_PUBLICATION = "아직 발행 전인 공고예요. 승인하면 사용자 화면·판정·새 공고 알림에 나와요.";

  private static final String DEFAULT_REVIEWER = "검수자";
  private static final String REOPENED = "다시 검수로 엶";

  private AdminReviewMessages() {}

  public static String invalidQueueSize(int maxSize) {
    return "size는 1~" + maxSize + " 사이예요";
  }

  public static String reviewer(String name) {
    return name != null ? name : DEFAULT_REVIEWER;
  }

  public static String reopened(String note) {
    return note == null ? REOPENED : REOPENED + " (" + note + ")";
  }

  public static String approved(boolean edited, int editCount) {
    if (!edited) {
      return "승인";
    }

    return editCount > 0 ? editCount + "칸 고쳐서 승인" : "고친 결과로 승인";
  }

  public static String approvalReleasesHeldFields(long held) {
    return "이미 사용자에게 보이는 공고예요. 승인하면 보류한 " + held + "칸이 화면·판정에 나와요.";
  }

  public static String itemCount(int count) {
    return count + "개";
  }
}
