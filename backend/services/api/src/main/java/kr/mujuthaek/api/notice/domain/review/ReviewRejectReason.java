package kr.mujuthaek.api.notice.domain.review;

// 프론트 반려 사유 선택지와 같은 순서예요
public enum ReviewRejectReason {
  DUPLICATE("중복 공고"),
  SOURCE_MISMATCH("원문과 다름 · 다시 추출"),
  OUT_OF_SCOPE("서비스 대상 아님"),
  CLOSED("마감된 공고");

  private final String label;

  ReviewRejectReason(String label) {
    this.label = label;
  }

  public String label() {
    return label;
  }
}
