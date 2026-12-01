package kr.mujuthaek.api.notice.controller;

import kr.mujuthaek.api.notice.controller.spec.AdminExtractionStatsApiSpec;
import kr.mujuthaek.api.notice.service.internal.AdminExtractionStatsService;
import lombok.*;
import org.springframework.web.bind.annotation.*;
import tools.jackson.databind.JsonNode;

// 관리자 「추출 비용·품질」 (설명은 {@link AdminExtractionStatsApiSpec}). 공고 검수 경로 아래에 두어 「추출 과정 보기」처럼 공고 검수 권한으로
// 열려요(SecurityConfig의 /api/admin/reviews/**)
@RequiredArgsConstructor(access = AccessLevel.PACKAGE)
@RestController
@RequestMapping("/api/admin/reviews/extraction-stats")
class AdminExtractionStatsController implements AdminExtractionStatsApiSpec {

  private final AdminExtractionStatsService stats;

  @Override
  @GetMapping
  public JsonNode stats(@RequestParam(defaultValue = "30") int days) {
    return stats.stats(days);
  }
}
