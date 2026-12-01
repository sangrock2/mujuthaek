package kr.mujuthaek.api.eligibility.rule.frame.type;

// 누구 소득을 몇 인 기준으로
public enum IncomeBasis {
  // 세대 월소득, 세대 가구원 수
  HOUSEHOLD,

  // 본인 월소득, 1인
  APPLICANT,

  // 본인 + 부모 월소득 합, 본인과 부모의 가구원 수
  APPLICANT_AND_PARENTS,

  // 세대주면 세대 기준, 세대원이면 본인 기준
  HOUSEHOLD_IF_HEAD
}
