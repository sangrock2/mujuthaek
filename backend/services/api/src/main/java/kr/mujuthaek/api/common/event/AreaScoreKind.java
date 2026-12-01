package kr.mujuthaek.api.common.event;

public enum AreaScoreKind {
  LIVING,
  COMMERCIAL;

  public static boolean supports(String value) {
    for (AreaScoreKind kind : values()) {
      if (kind.name().equals(value)) {
        return true;
      }
    }

    return false;
  }
}
