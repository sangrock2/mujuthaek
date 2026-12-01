package kr.mujuthaek.api.area.domain.geocode;

public enum GeocodeSearchFailure {
  // 승인키가 설정되지 않음 (부르지 않음)
  NO_KEY,

  // 승인키 오류·만료 (E0001, E0014)
  KEY_REJECTED,

  // 하루 호출 수를 넘음 (부르지 않음)
  RATE_LIMITED,

  // 시스템 오류(-999)·HTTP 오류·연결 실패가 재시도 뒤에도 계속됨
  UNAVAILABLE
}
