package kr.mujuthaek.api.eligibility.rule.frame.type;

public enum RegionBasis {
  // 주민등록 주소지 (개인은 본인, 법인은 대표자)
  RESIDENCE,

  // 사업장(본점) 소재지
  BUSINESS_SITE,

  // 둘 중 하나
  RESIDENCE_OR_BUSINESS_SITE
}
