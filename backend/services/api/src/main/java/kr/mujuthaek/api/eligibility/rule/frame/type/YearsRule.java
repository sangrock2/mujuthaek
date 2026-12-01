package kr.mujuthaek.api.eligibility.rule.frame.type;

public enum YearsRule {
  // N년 이내 (N년 전 같은 날 포함)
  WITHIN,

  // N년이 지나지 않음 (미만)
  UNDER,

  // N년 이상 지남
  AT_LEAST,

  // N년이 넘게 지남 (초과)
  OVER
}
