package kr.mujuthaek.api.area.domain.enums;

public enum AreaLoadRequestResult {
  // 새로 기다리게 넣었어요
  QUEUED,

  // 같은 파일이 이미 성공해서 SKIPPED로 남겼어요
  ALREADY_LOADED,

  // 같은 파일이 이미 기다리거나 도는 중이에요
  IN_PROGRESS
}
