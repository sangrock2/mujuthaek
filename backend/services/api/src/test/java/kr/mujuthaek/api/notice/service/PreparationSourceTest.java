package kr.mujuthaek.api.notice.service;

import static org.assertj.core.api.Assertions.assertThat;
import static org.mockito.Mockito.mock;
import static org.mockito.Mockito.when;

import java.time.Clock;
import java.time.LocalDate;
import java.time.OffsetDateTime;
import java.util.List;
import java.util.UUID;
import kr.mujuthaek.api.notice.NoticeFixtures;
import kr.mujuthaek.api.notice.repository.PreparationSourceRepository;
import kr.mujuthaek.api.notice.repository.PreparationSourceRepository.SourceRow;
import org.junit.jupiter.api.Test;
import tools.jackson.databind.json.JsonMapper;
import tools.jackson.databind.node.ObjectNode;

class PreparationSourceTest {
  private final JsonMapper json = JsonMapper.builder().build();

  @Test
  void earlyClosureRefreshesSameVersionAndRetainsNonApplicationDates() {
    var id = UUID.randomUUID();
    var repo = mock(PreparationSourceRepository.class);
    var query = new PreparationSourceQuery(repo, json, Clock.systemUTC());
    var payload = NoticeFixtures.payload(id, 1);
    var notice = (ObjectNode) payload.path("notice");
    notice.set(
        "schedules",
        json.readTree(
            """
        [
          {"id":"first","kinds":["APPLICATION"],"startsAt":{"value":"2026-11-23"},"endsAt":{"value":"2026-11-23"}},
          {"id":"second","kinds":["APPLICATION"],"startsAt":{"value":"2026-11-24"},"endsAt":{"value":"2026-11-24"}},
          {"id":"docs","kinds":["DOCUMENT_SUBMISSION"],"startsAt":{"value":"2026-11-25"},"endsAt":{"value":"2026-11-26"}},
          {"id":"results","kinds":["ANNOUNCEMENT"],"startsAt":{"value":"2026-11-30"},"endsAt":{"value":"2026-11-30"}}
        ]
        """));
    var date = LocalDate.of(2026, 11, 23);
    var link = "https://apply.gh.or.kr/850";
    var now = OffsetDateTime.parse("2026-11-23T11:00:00+09:00");
    var before =
        new SourceRow(
            id,
            id,
            "HOUSING",
            "모집",
            "GH",
            "CLOSED",
            date,
            date,
            link,
            null,
            null,
            1,
            true,
            now,
            payload.toString(),
            "[]");
    var after =
        new SourceRow(
            id,
            id,
            "HOUSING",
            "모집",
            "GH",
            "CLOSED",
            date,
            date,
            link,
            date,
            link,
            1,
            true,
            now,
            payload.toString(),
            "[]");
    when(repo.findAll(List.of(id))).thenReturn(List.of(before)).thenReturn(List.of(after));

    var original = query.findAll(List.of(id)).get(id);
    var closed = query.findAll(List.of(id)).get(id);

    assertThat(closed.revision()).isNotEqualTo(original.revision());
    assertThat(
            closed
                .content()
                .path("schedules")
                .valueStream()
                .map(s -> s.path("id").asString())
                .toList())
        .containsExactly("first", "docs", "results");
    assertThat(closed.content().path("followUps").path(0).path("detailUrl").asString())
        .isEqualTo(link);
  }

  @Test
  void fingerprintIgnoresOrderingAndDisplayFlagsButRetainsMeaning() {
    var a =
        json.readTree(
            "{\"items\":[{\"id\":\"a\",\"current\":false,\"text\":\"  same   words \"},{\"id\":\"b\"}]}");
    var b =
        json.readTree(
            "{\"items\":[{\"id\":\"b\"},{\"text\":\"same words\",\"current\":true,\"id\":\"a\"}]}");
    assertThat(PreparationSource.fingerprint(a)).isEqualTo(PreparationSource.fingerprint(b));
    assertThat(PreparationSource.fingerprint(json.readTree("[\"a,b\",\"c\"]")))
        .isNotEqualTo(PreparationSource.fingerprint(json.readTree("[\"a\",\"b,c\"]")));
    assertThat(PreparationSource.fingerprint(json.readTree("{\"page\":1}")))
        .isNotEqualTo(PreparationSource.fingerprint(json.readTree("{\"page\":2}")));
  }
}
