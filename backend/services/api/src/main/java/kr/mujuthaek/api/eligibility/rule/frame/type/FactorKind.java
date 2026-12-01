package kr.mujuthaek.api.eligibility.rule.frame.type;

public enum FactorKind {
  // 소득 기준에 쓰는 가구원 수
  HOUSEHOLD_SIZE,

  // since 이후 출생(태아 포함) 자녀 수
  NEWBORN_CHILDREN,

  // 미성년 자녀 수 (태아 포함)
  CHILDREN,

  // 맞벌이
  DUAL_INCOME
}
