package kr.mujuthaek.api.common.report;

public enum ReportStatus {
  NEW,
  DOING,
  DONE;

  public static boolean supports(String code) {
    for (ReportStatus status : values()) {
      if (status.name().equals(code)) {
        return true;
      }
    }

    return false;
  }

  public static int countIndex(String code) {
    if (NEW.name().equals(code)) {
      return 0;
    }

    return DOING.name().equals(code) ? 1 : 2;
  }
}
