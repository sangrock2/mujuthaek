package kr.mujuthaek.api.eligibility.rule.enums;

// 대상끼리 견주는 기본 자격. 거주지는 지역 우선 대상과 전국 대상처럼 대상마다 정상적으로 다를 수 있어 견주지 않아요
public enum BasicCriterion {
  HOMELESS("무주택"),
  INCOME("소득");

  private final String label;

  BasicCriterion(String label) {
    this.label = label;
  }

  public String label() {
    return label;
  }
}
