package kr.mujuthaek.api.notice.domain.review;

public enum ReviewQueueStatus {
  PENDING,
  APPROVED,
  REJECTED,
  SUPERSEDED,
  UNKNOWN;

  public static ReviewQueueStatus fromCode(String code) {
    for (ReviewQueueStatus status : values()) {
      if (status.name().equals(code)) {
        return status;
      }
    }

    return UNKNOWN;
  }
}
