package kr.mujuthaek.api.notice.domain.review;

public enum ReviewQueueKind {
  NOTICE,
  BENEFIT;

  public static ReviewQueueKind fromCode(String code) {
    for (ReviewQueueKind kind : values()) {
      if (kind.name().equals(code)) {
        return kind;
      }
    }

    return null;
  }
}
