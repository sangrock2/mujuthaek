package kr.mujuthaek.api.notification.controller;

import kr.mujuthaek.api.notification.controller.spec.AdminNotificationApiSpec;
import kr.mujuthaek.api.notification.dto.response.AdminNotificationStatsResponse;
import kr.mujuthaek.api.notification.service.internal.NotificationStatsService;
import lombok.*;
import org.springframework.web.bind.annotation.*;

// 관리자 「알림」 화면 (설명은 {@link AdminNotificationApiSpec})
@RequiredArgsConstructor(access = AccessLevel.PACKAGE)
@RestController
class AdminNotificationController implements AdminNotificationApiSpec {

  private final NotificationStatsService stats;

  @Override
  @GetMapping("/api/admin/notifications/stats")
  public AdminNotificationStatsResponse stats(@RequestParam(defaultValue = "7") int days) {
    return stats.stats(days);
  }
}
