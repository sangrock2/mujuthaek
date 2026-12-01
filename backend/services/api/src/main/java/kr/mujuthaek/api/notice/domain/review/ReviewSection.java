package kr.mujuthaek.api.notice.domain.review;

public enum ReviewSection {
  NOTICE("notice", "공고"),
  LOCATIONS("locations", "위치"),
  SCHEDULES("schedules", "일정"),
  SUPPLY_GROUPS("supplyGroups", "공급"),
  ELIGIBILITY("eligibility", "자격 조건"),
  SELECTION_RULES("selectionRules", "선정 기준"),
  REQUIRED_DOCUMENTS("requiredDocuments", "서류"),
  GUIDANCE("guidance", "안내");

  private final String key;
  private final String label;

  ReviewSection(String key, String label) {
    this.key = key;
    this.label = label;
  }

  public String label() {
    return label;
  }

  public static ReviewSection fromKey(String key) {
    for (ReviewSection section : values()) {
      if (section.key.equals(key)) {
        return section;
      }
    }

    return null;
  }
}
