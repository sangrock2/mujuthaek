package kr.mujuthaek.api.eligibility.rule.constants;

public final class EligibilityMessages {

  public static final String CHECK_SOURCE_CONDITIONS = "원문 조건을 확인해 주세요";
  public static final String MISSING_YEAR_REFERENCE_AMOUNT = "그해 기준 금액을 아직 준비하지 못했어요";
  public static final String MISSING_HOUSEHOLD_SIZE = "세대원 수를 넣으면 판정돼요";
  public static final String MISSING_MARITAL_STATUS = "혼인 상태를 넣으면 판정돼요";
  public static final String MISSING_HOMELESS_PERIOD = "무주택 기간을 넣으면 판정돼요";
  public static final String INSUFFICIENT_HOMELESS_PERIOD = "무주택 기간이 모자라요";
  public static final String MISSING_BIRTH_DATE = "생년월일을 넣으면 판정돼요";
  public static final String CHECK_BIRTHDAY = "생일이 지났는지에 따라 달라져요. 직접 확인해 주세요";
  public static final String INCOME_ABOVE_LIMIT = "소득이 기준을 넘어요";
  public static final String MISSING_CHILD_COUNT = "자녀 수를 넣으면 판정돼요";

  private EligibilityMessages() {}
}
