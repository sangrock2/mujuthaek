package kr.mujuthaek.api.area.domain.geocode;

public enum GeocodeStatus {
  // 사전 주소의 출입구 좌표
  OK,

  // 법정동 대표점 (대략 위치)
  APPROX,

  FAILED
}
