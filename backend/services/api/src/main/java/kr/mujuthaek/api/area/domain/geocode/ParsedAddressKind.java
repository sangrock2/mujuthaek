package kr.mujuthaek.api.area.domain.geocode;

public enum ParsedAddressKind {
  // 도로명 + 건물번호
  ROAD,

  // 법정동·리 + 지번
  JIBUN,

  // 지역은 있지만 번호가 없음 (예: ○○지구 A17블록, ○○구 일대)
  AREA_ONLY,

  // 지역도 번호도 못 찾음
  UNKNOWN
}
