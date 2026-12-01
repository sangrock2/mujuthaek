package kr.mujuthaek.api.eligibility.controller;

import jakarta.validation.Valid;
import java.util.UUID;
import kr.mujuthaek.api.eligibility.controller.spec.BenefitSearchApiSpec;
import kr.mujuthaek.api.eligibility.dto.request.*;
import kr.mujuthaek.api.eligibility.dto.response.*;
import kr.mujuthaek.api.eligibility.service.*;
import lombok.*;
import org.springframework.http.*;
import org.springframework.web.bind.annotation.*;

// 혜택 맞춤 목록·판정 (설명은 {@link BenefitSearchApiSpec}). 판정이 섞여서 eligibility에 있어요
@RequiredArgsConstructor(access = AccessLevel.PACKAGE)
@RestController
class BenefitSearchController implements BenefitSearchApiSpec {

  private final BenefitSearchService search;
  private final BenefitEvaluationService evaluations;

  @Override
  @PostMapping("/api/v1/benefits/search")
  public ResponseEntity<BenefitSearchResponse> search(@Valid @RequestBody BenefitSearchRequest request) {
    return ResponseEntity.ok().cacheControl(CacheControl.noStore()).body(search.search(request));
  }

  @Override
  @PostMapping("/api/v1/benefits/{id}/evaluate")
  public ResponseEntity<BenefitEvaluationResponse> evaluate(@PathVariable UUID id, @Valid @RequestBody EvaluateRequest request) {
    return ResponseEntity.ok().cacheControl(CacheControl.noStore()).body(evaluations.evaluate(id, request.applicant().toApplicant()));
  }
}
