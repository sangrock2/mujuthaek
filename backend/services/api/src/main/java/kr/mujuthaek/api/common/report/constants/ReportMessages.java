package kr.mujuthaek.api.common.report.constants;

public final class ReportMessages {

  public static final String MISSING_CORRECTION = "맞는 값이나 설명 중 하나는 적어 주세요";
  public static final String CONTROL_CHARACTERS = "제보에 쓸 수 없는 문자(제어 문자)가 있어요";
  public static final String PERSONAL_INFO = "설명에 휴대폰 번호·주민등록번호는 적지 말아 주세요";
  public static final String INVALID_STATUS = "status는 NEW·DOING·DONE 중 하나예요";
  public static final String ALREADY_RESOLVED = "이미 처리한 제보예요";

  private ReportMessages() {}

  public static String dailyLimit(int limit) {
    return "제보는 하루에 " + limit + "건까지 보낼 수 있어요";
  }
}
