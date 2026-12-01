package kr.mujuthaek.api.eligibility.controller;

import jakarta.validation.Valid;
import kr.mujuthaek.api.eligibility.controller.spec.LoanApiSpec;
import kr.mujuthaek.api.eligibility.dto.request.LoanEvaluateRequest;
import kr.mujuthaek.api.eligibility.model.LoanResult;
import kr.mujuthaek.api.eligibility.service.LoanQueryService;
import lombok.*;
import org.springframework.http.*;
import org.springframework.web.bind.annotation.*;

// 대출 자격 판정 (설명은 {@link LoanApiSpec})
@RequiredArgsConstructor(access = AccessLevel.PACKAGE)
@RestController
@RequestMapping("/api/v1/eligibility")
class LoanController implements LoanApiSpec {

  private final LoanQueryService loans;

  @Override
  @PostMapping("/loans/evaluate")
  public ResponseEntity<LoanResult> evaluate(@Valid @RequestBody LoanEvaluateRequest request) {
    return ResponseEntity.ok().cacheControl(CacheControl.noStore()).body(loans.judge(request.profile(), request.asOf()));
  }
}
