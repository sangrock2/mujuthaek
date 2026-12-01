package kr.mujuthaek.api.notice.controller;

import jakarta.validation.Valid;
import java.security.Principal;
import java.util.UUID;
import kr.mujuthaek.api.benefit.service.BenefitQueryService;
import kr.mujuthaek.api.notice.controller.spec.AdminBenefitReviewApiSpec;
import kr.mujuthaek.api.notice.dto.request.AdminReviewDecisionRequest;
import kr.mujuthaek.api.notice.dto.response.*;
import kr.mujuthaek.api.notice.service.internal.*;
import lombok.*;
import org.springframework.web.bind.annotation.*;

// 관리자 혜택(주거·이주 정책) 검수 (설명은 {@link AdminBenefitReviewApiSpec})
@RequiredArgsConstructor(access = AccessLevel.PACKAGE)
@RestController
@RequestMapping("/api/admin/benefit-reviews")
class AdminBenefitReviewController implements AdminBenefitReviewApiSpec {

  private final AdminBenefitReviewService reviews;
  private final AdminReviewService queue;
  private final BenefitQueryService benefits;

  @Override
  @GetMapping("/publication/{eventId}")
  public AdminReviewPublicationResponse publication(@PathVariable UUID eventId) {
    return benefits.reviewPublication(eventId)
        .map(result -> new AdminReviewPublicationResponse(result.outcome(), result.publicId(), result.version())).orElseGet(AdminReviewPublicationResponse::pending);
  }

  @Override
  @GetMapping("/counts")
  public AdminBenefitReviewCountsResponse counts() {
    return reviews.counts();
  }

  @Override
  @GetMapping("/{id}")
  public AdminBenefitReviewDetailResponse detail(@PathVariable UUID id) {
    return reviews.detail(id.toString());
  }

  @Override
  @PostMapping("/{id}/approve")
  public AdminReviewDecisionResponse approve(@PathVariable UUID id, @Valid @RequestBody(required = false) AdminReviewDecisionRequest request, Principal principal) {
    var result = reviews.approve(id.toString(), request, reviewer(principal));
    queue.clearQueueCache();

    return result;
  }

  @Override
  @PostMapping("/{id}/reject")
  public AdminReviewDecisionResponse reject(@PathVariable UUID id, @Valid @RequestBody(required = false) AdminReviewDecisionRequest request, Principal principal) {
    var result = reviews.reject(id.toString(), request, reviewer(principal));
    queue.clearQueueCache();

    return result;
  }

  private static String reviewer(Principal principal) {
    return principal == null ? null : principal.getName();
  }
}
