package kr.mujuthaek.api.notification.event;

import kr.mujuthaek.api.common.event.*;
import kr.mujuthaek.api.notification.service.internal.NoticeNotificationService;
import lombok.*;
import org.springframework.stereotype.Component;
import org.springframework.transaction.event.*;

// notice 내부 이벤트를 받아 알림 요청을 만들어요. BenefitNotificationListener와 같이 커밋 직전(BEFORE_COMMIT)에 받아서 공고 저장과 알림 요청(아웃박스)이 한 트랜잭션이에요
@RequiredArgsConstructor(access = AccessLevel.PACKAGE)
@Component
class NoticeNotificationListener {

  private final NoticeNotificationService notifications;

  @TransactionalEventListener(phase = TransactionPhase.BEFORE_COMMIT)
  void on(NoticePublished event) {
    notifications.onPublished(event);
  }

  @TransactionalEventListener(phase = TransactionPhase.BEFORE_COMMIT)
  void on(NoticeUpdated event) {
    notifications.onUpdated(event);
  }
}
