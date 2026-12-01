package kr.mujuthaek.api.area.domain.geocode;

public enum AddressMatchMethod {
  // 받은 도로명(띄어쓰기만 지움)과 번호가 그대로 맞음
  FILE,

  // 도로명 오타를 같은 시군구의 비슷한 도로명으로 고쳐서 찾음 (후보 중 하나만 맞을 때만)
  FUZZY
}
