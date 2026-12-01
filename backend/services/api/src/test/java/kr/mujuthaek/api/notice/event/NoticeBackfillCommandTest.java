package kr.mujuthaek.api.notice.event;

import static org.assertj.core.api.Assertions.*;

import kr.mujuthaek.api.notice.domain.enums.NoticeBackfillKind;
import org.junit.jupiter.api.Test;

class NoticeBackfillCommandTest {

  @Test
  void 보낼_이벤트_종류를_읽는다() {
    assertThat(NoticeBackfillCommand.kinds("published, LOCATIONS")).containsExactlyInAnyOrder(NoticeBackfillKind.PUBLISHED, NoticeBackfillKind.LOCATIONS);
    assertThat(NoticeBackfillCommand.kinds("locations,")).containsExactly(NoticeBackfillKind.LOCATIONS);
  }

  @Test
  void 모르는_종류나_빈_값은_거절한다() {
    assertThatThrownBy(() -> NoticeBackfillCommand.kinds("closed")).isInstanceOf(IllegalArgumentException.class);
    assertThatThrownBy(() -> NoticeBackfillCommand.kinds(" , ")).isInstanceOf(IllegalArgumentException.class);
  }
}
