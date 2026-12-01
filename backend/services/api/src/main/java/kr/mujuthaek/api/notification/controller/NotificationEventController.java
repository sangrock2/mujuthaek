package kr.mujuthaek.api.notification.controller;

import java.util.UUID;
import kr.mujuthaek.api.notification.controller.spec.NotificationEventApiSpec;
import kr.mujuthaek.api.notification.service.internal.InboxService;
import lombok.*;
import org.springframework.http.ResponseEntity;
import org.springframework.web.bind.annotation.*;

// 알림을 봤는지·눌렀는지 알려 받기 (설명은 {@link NotificationEventApiSpec})
@RequiredArgsConstructor(access = AccessLevel.PACKAGE)
@RestController
class NotificationEventController implements NotificationEventApiSpec {

  private final InboxService inbox;

  @Override
  @PostMapping("/api/v1/notifications/{id}/shown")
  public ResponseEntity<Void> shown(@PathVariable UUID id) {
    inbox.markShown(id);

    return ResponseEntity.noContent().build();
  }

  @Override
  @PostMapping("/api/v1/notifications/{id}/clicked")
  public ResponseEntity<Void> clicked(@PathVariable UUID id) {
    inbox.markClicked(id);

    return ResponseEntity.noContent().build();
  }
}
