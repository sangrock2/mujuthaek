package kr.mujuthaek.api.common.openapi.constants;

public final class ApiSpecMessages {

  public static final String NEXT_CURSOR_PARAMETER = "이전 응답의 nextCursor. 첫 요청이면 비워요";
  public static final String PAGE_SIZE_PARAMETER = "한 번에 받을 개수 (기본 20, 1~100)";
  public static final String CURSOR_PAGINATION = "응답의 nextCursor를 다음 요청의 cursor로 넘기면 이어서 받아요(hasNext가 false면 끝).";
  public static final String REVIEW_UNAVAILABLE = "NOTICE_REVIEW_UNAVAILABLE — 검수 서버에 연결하지 못했어요";
  public static final String NOTICE_NOT_FOUND = "NOTICE_NOT_FOUND — 공고가 없거나 숨김·공개 전이에요";
  public static final String INVALID_CURSOR_SORT = "INVALID_CURSOR — cursor가 올바르지 않거나 다른 정렬로 만든 거예요";
  public static final String INVALID_PAGE_SIZE_OR_CURSOR = "VALIDATION_FAILED — size가 1~100 밖이에요. INVALID_CURSOR — cursor가 올바르지 않아요";
  public static final String LOGIN_REQUIRED = "UNAUTHENTICATED — 로그인하지 않았어요";
  public static final String JUDGMENT_INPUT_PRIVACY = "판정 입력은 저장하지 않고 응답은 캐시하지 않아요(no-store).";
  public static final String INVALID_APPLICANT = "VALIDATION_FAILED — applicant가 없거나 형식이 맞지 않아요";
  public static final String AREA_SITE_NOT_FOUND = "AREA_SITE_NOT_FOUND — 없는 위치이거나 좌표를 아직 못 찾은 위치예요";
  public static final String CHAT_MESSAGE_NOT_FOUND = "CHAT_MESSAGE_NOT_FOUND — 없는 메시지예요";
  public static final String REPORT_ALREADY_RESOLVED = "CONFLICT — 이미 처리한 제보예요";
  public static final String INVALID_REPORT_STATUS = "VALIDATION_FAILED — status가 NEW·DOING·DONE이 아니에요";
  public static final String PUBLICATION_EVENT = "응답의 eventId로 공개 반영을 조회할 수 있어요.";

  private ApiSpecMessages() {}
}
