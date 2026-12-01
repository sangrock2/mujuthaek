package kr.mujuthaek.api.user.domain.enums;

public enum PreparationDocumentState {
  TODO,
  DONE,
  NOT_APPLICABLE,
  CHECK_REQUIRED,
  RECHECK_REQUIRED;

  public static PreparationDocumentState fromCode(String code) {
    for (PreparationDocumentState state : values()) {
      if (state.name().equals(code)) {
        return state;
      }
    }

    return null;
  }
}
