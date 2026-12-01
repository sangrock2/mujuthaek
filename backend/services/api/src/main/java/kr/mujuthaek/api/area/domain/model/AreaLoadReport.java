package kr.mujuthaek.api.area.domain.model;

import java.util.*;
import kr.mujuthaek.api.area.domain.enums.AreaLoadStatus;

// 적재 결과. area.load_runs 한 줄과 같아요
public record AreaLoadReport(
    UUID runId,
    AreaLoadStatus status,
    int rowsIn,
    int rowsSkipped,
    int rowsRejected,
    int rowsFixed,
    int rowsInserted,
    int rowsUpdated,
    int rowsUnchanged,
    int rowsDeleted,
    Map<String, Integer> rejectReasons,
    String error
) {

  public static AreaLoadReport skipped(UUID runId) {
    return new AreaLoadReport(runId, AreaLoadStatus.SKIPPED, 0, 0, 0, 0, 0, 0, 0, 0, Map.of(), null);
  }

  public static AreaLoadReport failed(UUID runId, String error) {
    return new AreaLoadReport(runId, AreaLoadStatus.FAILED, 0, 0, 0, 0, 0, 0, 0, 0, Map.of(), error);
  }

  // 테이블 내용이 바뀌었는지 (세권·점수를 다시 계산할지)
  public boolean changedData() {
    return status == AreaLoadStatus.SUCCEEDED && rowsInserted + rowsUpdated + rowsDeleted > 0;
  }
}
