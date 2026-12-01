package kr.mujuthaek.api.eligibility.controller;

import java.util.UUID;
import kr.mujuthaek.api.eligibility.controller.spec.NoticeRegulationApiSpec;
import kr.mujuthaek.api.eligibility.dto.response.NoticeRegulationResponse;
import kr.mujuthaek.api.eligibility.service.NoticeRegulationService;
import lombok.*;
import org.springframework.web.bind.annotation.*;

// 공고 지역의 규제지역 안내 (설명은 {@link NoticeRegulationApiSpec})
@RequiredArgsConstructor(access = AccessLevel.PACKAGE)
@RestController
@RequestMapping("/api/v1/eligibility/notices")
class NoticeRegulationController implements NoticeRegulationApiSpec {

  private final NoticeRegulationService regulation;

  @Override
  @GetMapping("/{id}/regulation")
  public NoticeRegulationResponse regulation(@PathVariable UUID id) {
    return regulation.forNotice(id);
  }
}
