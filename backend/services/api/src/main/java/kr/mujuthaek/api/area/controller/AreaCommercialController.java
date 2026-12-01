package kr.mujuthaek.api.area.controller;

import java.util.UUID;
import kr.mujuthaek.api.area.controller.spec.AreaCommercialApiSpec;
import kr.mujuthaek.api.area.domain.model.CommercialScore;
import kr.mujuthaek.api.area.service.AreaCommercialService;
import kr.mujuthaek.api.common.exception.*;
import lombok.*;
import org.springframework.web.bind.annotation.*;

// 공공 상가 위치의 상권 점수 (설명은 {@link AreaCommercialApiSpec}). API 문서의 GET
// /areas/commercial/{siteId}?industry=예요
@RequiredArgsConstructor(access = AccessLevel.PACKAGE)
@RestController
@RequestMapping("/api/v1/areas/commercial")
class AreaCommercialController implements AreaCommercialApiSpec {

  private final AreaCommercialService commercial;

  @Override
  @GetMapping("/{siteId}")
  public CommercialScore score(@PathVariable UUID siteId, @RequestParam(required = false) String industry) {
    return commercial.score(siteId, industry).orElseThrow(() -> new CustomException(ErrorCode.AREA_SITE_NOT_FOUND));
  }
}
