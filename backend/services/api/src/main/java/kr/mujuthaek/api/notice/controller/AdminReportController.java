package kr.mujuthaek.api.notice.controller;

import jakarta.validation.Valid;
import java.security.Principal;
import java.util.UUID;
import kr.mujuthaek.api.notice.controller.spec.AdminReportApiSpec;
import kr.mujuthaek.api.notice.dto.request.AdminReportResolveRequest;
import kr.mujuthaek.api.notice.dto.response.*;
import kr.mujuthaek.api.notice.service.internal.*;
import lombok.*;
import org.springframework.web.bind.annotation.*;

// 관리자 제보 화면 API (설명은 {@link AdminReportApiSpec})
@RequiredArgsConstructor(access = AccessLevel.PACKAGE)
@RestController
@RequestMapping("/api/admin/reports")
class AdminReportController implements AdminReportApiSpec {

  private final NoticeReportService reports;
  private final AdminReportQueueService queue;

  @Override
  @GetMapping
  public AdminReportListResponse list(@RequestParam(required = false) String status) {
    return reports.list(status);
  }

  @Override
  @GetMapping("/counts")
  public AdminReportListResponse.Counts counts() {
    return reports.counts();
  }

  @Override
  @GetMapping("/queue")
  public AdminReportQueueResponse queue(@RequestParam(defaultValue = "NEW") String status, @RequestParam(required = false) String cursor, @RequestParam(defaultValue = "20") int size) {
    return queue.queue(status, cursor, size);
  }

  @Override
  @GetMapping("/{id}")
  public AdminReportDetailResponse detail(@PathVariable UUID id) {
    return reports.detail(id);
  }

  @Override
  @PostMapping("/{id}/start")
  public AdminReportDetailResponse start(@PathVariable UUID id, Principal principal) {
    return reports.start(id, admin(principal));
  }

  @Override
  @PostMapping("/{id}/review")
  public AdminReportReviewResponse review(@PathVariable UUID id, Principal principal) {
    return reports.openReview(id, admin(principal));
  }

  @Override
  @PostMapping("/{id}/resolve")
  public AdminReportDetailResponse resolve(@PathVariable UUID id, @Valid @RequestBody AdminReportResolveRequest request, Principal principal) {
    return reports.resolve(id, request, admin(principal));
  }

  private static String admin(Principal principal) {
    return principal == null ? null : principal.getName();
  }
}
