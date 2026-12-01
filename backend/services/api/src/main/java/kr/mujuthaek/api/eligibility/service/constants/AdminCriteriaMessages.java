package kr.mujuthaek.api.eligibility.service.constants;

public final class AdminCriteriaMessages {

  public static final String INVALID_YEAR = "year는 2000~2200 사이예요";
  public static final String END_BEFORE_START = "해제일은 지정일보다 앞설 수 없어요";
  public static final String REGULATED_AREA_NOT_FOUND = "규제지역을 찾을 수 없어요";
  public static final String EXPECTED_JSON_OBJECT = "data는 JSON 객체여야 해요";
  public static final String MISSING_RANK_CRITERIA = "순위 요건은 ranks 목록이나 byNoticeType이 있어야 해요";
  public static final String MISSING_HOUSEHOLD_AMOUNTS = "소득 기준은 monthlyWon에 1인 가구부터 금액이 있어야 해요";
  public static final String INVALID_HOUSEHOLD_KEY = "monthlyWon의 키는 가구원 수(1, 2, …)예요: ";
  public static final String NONPOSITIVE_HOUSEHOLD_AMOUNT = "monthlyWon의 금액은 0보다 큰 원 단위 정수예요: ";
  public static final String INVALID_KIND = "kind는 MEDIAN_INCOME·URBAN_WORKER_INCOME·RANK_CRITERIA 중 하나예요";

  private AdminCriteriaMessages() {}

  public static String invalidStartYear(int year) {
    return "적용 시작일은 " + year + "년 안이어야 해요";
  }

  public static String invalidEndDate(java.time.LocalDate start) {
    return "해제일은 지정일(" + start + ") 뒤여야 해요";
  }
}
