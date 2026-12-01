package kr.mujuthaek.api.traffic.log.classification;

// 요청 영역
public enum RequestArea {
  API,
  ADMIN,
  AUTH,
  LOGIN,

  // 프론트 서버가 넘긴 화면 요청(주소를 직접 연 것). 응답 코드·처리 시간은 몰라요
  PAGE
}
