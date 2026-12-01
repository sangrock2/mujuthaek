package kr.mujuthaek.api.eligibility.controller;

import jakarta.validation.Valid;
import java.time.Duration;
import java.util.UUID;
import kr.mujuthaek.api.eligibility.controller.spec.EligibilityApiSpec;
import kr.mujuthaek.api.eligibility.dto.request.*;
import kr.mujuthaek.api.eligibility.dto.response.*;
import kr.mujuthaek.api.eligibility.rule.*;
import kr.mujuthaek.api.eligibility.service.*;
import lombok.*;
import org.springframework.http.*;
import org.springframework.web.bind.annotation.*;

// 판정 API (설명은 {@link EligibilityApiSpec}). 판정 API는 /eligibility 아래에 모아요 (판정 경로 B)
@RequiredArgsConstructor(access = AccessLevel.PACKAGE)
@RestController
@RequestMapping("/api/v1/eligibility")
class EligibilityController implements EligibilityApiSpec {

  // 판정 응답은 사용자 조건으로 계산한 값이라 어디에도 캐시하지 않아요
  static final CacheControl NO_STORE = CacheControl.noStore();

  private final CriteriaService criteria;
  private final SubscriptionScoreService scores;
  private final NoticeEvaluationService evaluations;
  private final PrepareCostService prepareCost;

  @Override
  @PostMapping("/prepare-cost")
  public ResponseEntity<PrepareCost.Result> prepareCost(@Valid @RequestBody PrepareCostRequest request) {
    return ResponseEntity.ok().cacheControl(NO_STORE).body(prepareCost.prepare(request.depositWon(), request.applicant().toApplicant()));
  }

  @Override
  @PostMapping("/notices/{id}/evaluate")
  public ResponseEntity<NoticeEvaluationResponse> evaluateNotice(@PathVariable UUID id, @Valid @RequestBody EvaluateRequest request) {
    return ResponseEntity.ok().cacheControl(NO_STORE).body(evaluations.evaluate(id, request.applicant().toApplicant()));
  }

  @Override
  @PostMapping("/subscription-score")
  public ResponseEntity<SubscriptionScore.Score> subscriptionScore(@Valid @RequestBody SubscriptionScoreRequest request) {
    return ResponseEntity.ok().cacheControl(NO_STORE).body(scores.score(request.applicant().toInput(), request.referenceDate()));
  }

  @Override
  @GetMapping("/criteria")
  public ResponseEntity<CriteriaResponse> criteria(@RequestParam(required = false) Integer year, @RequestParam(required = false) String noticeType) {
    return ResponseEntity.ok().cacheControl(CacheControl.maxAge(Duration.ofDays(1)).cachePublic()).body(criteria.criteria(year, noticeType));
  }
}
