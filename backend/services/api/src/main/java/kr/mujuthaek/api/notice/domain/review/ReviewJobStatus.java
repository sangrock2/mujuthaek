package kr.mujuthaek.api.notice.domain.review;

public enum ReviewJobStatus {
  IN_REVIEW,
  INTAKE_REVIEW,
  APPROVED,
  COMPLETED,
  PARTIAL,
  UNKNOWN;

  public static ReviewJobStatus fromCode(String code) {
    for (ReviewJobStatus status : values()) {
      if (status.name().equals(code)) {
        return status;
      }
    }

    return UNKNOWN;
  }
}
