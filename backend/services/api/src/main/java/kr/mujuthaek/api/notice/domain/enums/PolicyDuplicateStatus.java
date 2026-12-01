package kr.mujuthaek.api.notice.domain.enums;

public enum PolicyDuplicateStatus {
  PENDING(null),
  KEPT_BOTH("KEEP_BOTH"),
  HIDDEN("HIDE_LATER");

  private final String action;

  PolicyDuplicateStatus(String action) {
    this.action = action;
  }

  public static PolicyDuplicateStatus fromCode(String code) {
    for (PolicyDuplicateStatus status : values()) {
      if (status.name().equals(code)) {
        return status;
      }
    }

    return null;
  }

  public static PolicyDuplicateStatus fromAction(String action) {
    for (PolicyDuplicateStatus status : values()) {
      if (action.equals(status.action)) {
        return status;
      }
    }

    return null;
  }
}
