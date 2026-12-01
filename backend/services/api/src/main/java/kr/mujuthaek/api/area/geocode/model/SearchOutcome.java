package kr.mujuthaek.api.area.geocode.model;

import kr.mujuthaek.api.area.domain.geocode.GeocodeSearchFailure;
import java.util.List;

// 검색 API 한 번 부른 결과
public sealed interface SearchOutcome {

  // 결과가 하나 이상
  record Found(List<JusoResult> results, int totalCount) implements SearchOutcome {
    public Found {
      results = List.copyOf(results);
    }
  }

  // 정상 응답인데 결과 0개
  record NotFound() implements SearchOutcome {}

  // 검색어 문제로 API가 거절함(E0005~E0013, E0015: 너무 짧음·너무 김·범위 초과 등). 같은 검색어로 다시 불러도 같아서 재시도하지 않아요. 좌표 찾기에선 NOT_FOUND와 같게 다뤄요
  record Rejected(String errorCode) implements SearchOutcome {}

  // API를 쓸 수 없음 — 좌표 찾기에선 API_ERROR
  record Failed(GeocodeSearchFailure reason, String errorCode) implements SearchOutcome {}
}
