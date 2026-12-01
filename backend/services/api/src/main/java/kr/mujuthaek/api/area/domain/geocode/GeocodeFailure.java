package kr.mujuthaek.api.area.domain.geocode;

public enum GeocodeFailure {
  // 사전·검색 API·대표점 모두 없음
  NOT_FOUND,

  // 주소에서 지역도 번호도 못 읽음
  PARSE_FAILED,

  // 검색 API를 쓸 수 없었고(한도·장애·키 오류) 대표점도 없음 — 나중에 다시 하면 찾을 수 있어요
  API_ERROR,

  // 찾은 좌표가 주소의 시군구 경계에서 50m 넘게 밖 (사전 좌표 오류·검색 결과가 다른 시군구 등) — 좌표를 버려요
  OUT_OF_REGION
}
