package kr.mujuthaek.api.area.domain.geocode;

public enum SigunguBoundaryResult {
  // 경계 안 또는 50m 이내
  INSIDE,

  // 경계에서 50m 넘게 밖
  OUT_OF_REGION,

  // 그 시군구 경계 자료가 없음(경계를 아직 적재하지 않은 환경 등) — 검사하지 못해서 통과로 봐요
  NO_BOUNDARY
}
