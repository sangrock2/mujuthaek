package kr.mujuthaek.api.area.domain.geocode;

public enum GeocodeMethod {
  // 사전에서 받은 도로명 그대로
  FILE,

  // 사전에서 도로명 글자 하나 오타를 고쳐서
  FUZZY,

  // 검색 API로 찾은 도로명·번호로 사전에서
  SEARCH_API,

  // 사전에 없는 새 건물: 검색 API로 찾은 건물의 좌표제공 API 출입구 좌표
  COORD_API,

  // 법정동 대표점
  CENTROID
}
