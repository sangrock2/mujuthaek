package kr.mujuthaek.api.user.domain.enums;

public enum PreparationStatus {
  PREPARING,
  SUBMITTED,
  ARCHIVED;

  public static PreparationStatus fromCode(String code) {
    for (PreparationStatus status : values()) {
      if (status.name().equals(code)) {
        return status;
      }
    }

    return null;
  }
}
