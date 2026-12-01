package kr.mujuthaek.api.notice.domain.review;

public enum ReviewQueueReason {
  MUST,
  CHECK,
  FORMAT;

  public static ReviewQueueReason fromCode(String code) {
    for (ReviewQueueReason reason : values()) {
      if (reason.name().equals(code)) {
        return reason;
      }
    }

    return null;
  }
}
