package kr.mujuthaek.api.notice.event;

import java.util.*;
import kr.mujuthaek.api.notice.service.internal.NoticeBackfillService;
import kr.mujuthaek.api.notice.domain.enums.NoticeBackfillKind;
import lombok.*;
import org.springframework.boot.*;
import org.springframework.boot.autoconfigure.condition.ConditionalOnProperty;
import org.springframework.context.ConfigurableApplicationContext;
import org.springframework.core.env.Environment;
import org.springframework.stereotype.Component;

// 보충 발행 명령. 위치 요청은 DB에 저장되고 운영 API의 워커가 이어서 처리합니다. 공개 이벤트의 비동기 리스너를 위해 종료 대기 옵션을 둡니다
// <pre>
// ./gradlew bootRun --args='--notice.backfill=published,locations
//     [--notice.backfill.include-closed=true]
//     --spring.main.web-application-type=none --spring.rabbitmq.listener.simple.auto-startup=false
//     --notice.status-refresh.enabled=false
//     --mujuthaek.area.location-worker-enabled=false
//     --spring.task.execution.shutdown.await-termination=true
//     --spring.task.execution.shutdown.await-termination-period=5m'
// </pre>
@RequiredArgsConstructor(access = AccessLevel.PACKAGE)
@Component
@ConditionalOnProperty(name = "notice.backfill")
class NoticeBackfillCommand implements ApplicationRunner {

  private final NoticeBackfillService backfill;
  private final ConfigurableApplicationContext context;
  private final Environment env;

  @Override
  public void run(ApplicationArguments args) {
    int exit = 0;

    try {
      Map<NoticeBackfillKind, Integer> sent = backfill.republish(
          kinds(env.getRequiredProperty("notice.backfill")),
          env.getProperty("notice.backfill.include-closed", Boolean.class, false)
      );

      System.out.println("보충 발행: " + sent);
    } catch (IllegalArgumentException e) {
      System.out.println("실패: " + e.getMessage());
      exit = 1;
    }

    int code = exit;
    System.exit(SpringApplication.exit(context, () -> code));
  }

  // "published,locations" → {PUBLISHED, LOCATIONS}
  static Set<NoticeBackfillKind> kinds(String value) {
    Set<NoticeBackfillKind> kinds = EnumSet.noneOf(NoticeBackfillKind.class);

    for (String part : value.split(",")) {
      String name = part.strip().toUpperCase(Locale.ROOT);

      if (name.isEmpty()) {
        continue;
      }

      try {
        kinds.add(NoticeBackfillKind.valueOf(name));
      } catch (IllegalArgumentException e) {
        throw new IllegalArgumentException("published, locations 중에서 골라야 해요: " + part.strip());
      }
    }

    if (kinds.isEmpty()) {
      throw new IllegalArgumentException("보낼 이벤트를 하나 이상 골라야 해요 (published, locations)");
    }

    return kinds;
  }
}
