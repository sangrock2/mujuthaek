package kr.mujuthaek.api.notice.controller;

import kr.mujuthaek.api.notice.client.CollectorAdminClient;
import kr.mujuthaek.api.notice.controller.spec.AdminSourceApiSpec;
import lombok.*;
import org.springframework.web.bind.annotation.*;
import tools.jackson.databind.JsonNode;

// 관리자 수집 현황 (설명은 {@link AdminSourceApiSpec})
@RequiredArgsConstructor(access = AccessLevel.PACKAGE)
@RestController
@RequestMapping("/api/admin/sources")
class AdminSourceController implements AdminSourceApiSpec {

  private final CollectorAdminClient collector;

  @Override
  @GetMapping
  public JsonNode sources() {
    return collector.sources();
  }

  @Override
  @PostMapping("/{code}/pause")
  public JsonNode pause(@PathVariable String code) {
    return collector.setEnabled(code, false);
  }

  @Override
  @PostMapping("/{code}/run")
  public JsonNode run(@PathVariable String code) {
    return collector.runNow(code);
  }

  @Override
  @PostMapping("/{code}/resume")
  public JsonNode resume(@PathVariable String code) {
    return collector.setEnabled(code, true);
  }
}
