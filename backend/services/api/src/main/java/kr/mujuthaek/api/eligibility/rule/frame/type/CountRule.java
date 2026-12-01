package kr.mujuthaek.api.eligibility.rule.frame.type;

// 출생 자녀 세는 방법
public enum CountRule {
  // since 이후 출생 자녀가 1명이라도 있으면, 그 전에 태어난 미성년 자녀까지 함께 세요
  MINORS_IF_ANY_SINCE,

  // since 이후 출생 자녀만 세요
  BORN_SINCE_ONLY
}
