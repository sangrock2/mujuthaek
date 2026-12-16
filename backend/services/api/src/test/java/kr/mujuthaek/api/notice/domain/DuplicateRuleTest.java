package kr.mujuthaek.api.notice.domain;

import static org.assertj.core.api.Assertions.assertThat;

import java.time.LocalDate;
import java.util.Set;
import kr.mujuthaek.api.notice.domain.DuplicateRule.Identity;
import kr.mujuthaek.api.notice.domain.DuplicateRule.Publication;
import org.junit.jupiter.api.Test;

class DuplicateRuleTest {

  private static final LocalDate DAY = LocalDate.of(2026, 10, 16);
  private static final Identity BASE =
      new Identity("서울특별시 서초구청", DAY, "서초구 서리풀 청년아트타운 잔여세대 입주자 모집공고", Set.of("11650"));

  @Test
  void 단지가_일부만_겹치는_광역_모집은_단독_모집과_다르다() {
    Set<String> region = Set.of("47150");
    Identity multiple =
        new Identity(
            "LH",
            DAY,
            "구미시, 김천시, 의성군 행복주택 예비입주자 모집",
            region,
            Set.of("김천삼락 행복주택", "김천평화 행복주택", "구미송정포레"),
            "행복주택");
    Identity single =
        new Identity(
            "LH",
            DAY.plusDays(1),
            "김천삼락 행복주택 입주자격완화 예비입주자 모집",
            region,
            Set.of("김천삼락 행복주택"),
            "행복주택");
    Identity sameTitle =
        new Identity("LH", DAY, multiple.title(), region, single.complexNames(), "행복주택");

    assertThat(DuplicateRule.likelySame(multiple, single)).isFalse();
    assertThat(DuplicateRule.likelySame(single, multiple)).isFalse();
    assertThat(DuplicateRule.likelySame(multiple, sameTitle)).isFalse();
  }

  @Test
  void 단지_번호의_끝자리나_주택_유형만_같아도_합치지_않는다() {
    Identity one = new Identity("LH", DAY, "1단지 행복주택", Set.of(), Set.of("1단지 행복주택"), "행복주택");
    Identity eleven = new Identity("LH", DAY, "11단지 행복주택", Set.of(), Set.of("11단지 행복주택"), "행복주택");
    Identity unnamed = new Identity("LH", DAY, "다른 단지 행복주택", Set.of(), Set.of("행복주택"), "행복주택");

    assertThat(DuplicateRule.likelySame(one, eleven)).isFalse();
    assertThat(DuplicateRule.likelySame(eleven, one)).isFalse();
    assertThat(DuplicateRule.likelySame(one, unnamed)).isFalse();
  }

  @Test
  void 로마_숫자를_지우지_않고_공급_유형과_제목을_구분한다() {
    Set<String> names = Set.of("은슬림9");
    String title = "신혼·신생아 매입임대주택";
    Identity first = new Identity("SH", DAY, title + "Ⅰ", Set.of(), names, title + "Ⅰ");
    Identity second = new Identity("SH", DAY, title + "Ⅱ", Set.of(), names, title + "Ⅱ");
    Identity ascii = new Identity("SH", DAY, title + " I", Set.of(), names, title + " I");

    assertThat(DuplicateRule.likelySame(first, ascii)).isTrue();
    assertThat(DuplicateRule.likelySame(first, second)).isFalse();
    assertThat(
            DuplicateRule.likelySame(
                first,
                new Identity("SH", DAY, first.title(), Set.of(), names, second.supplyType())))
        .isFalse();
    assertThat(
            DuplicateRule.likelySame(
                first, new Identity("SH", DAY, second.title(), Set.of(), names, null)))
        .isFalse();
  }

  @Test
  void 옥류서원처럼_신청_기간이_겹치지_않으면_다른_모집이다() {
    Publication first = new Publication("sh", Set.of("pdf"), DAY, DAY.plusDays(5));
    Publication second =
        new Publication("myhome", Set.of("pdf"), DAY.plusDays(6), DAY.plusDays(12));

    assertThat(DuplicateRule.compatible(first, second)).isFalse();
    assertThat(DuplicateRule.compatible(second, first)).isFalse();
  }

  @Test
  void 같은_출처의_다른_글은_공고문_전체가_일치할_때만_합친다() {
    Publication combined = new Publication("gh", Set.of("49형·59형"), DAY, DAY);
    Publication unknown = new Publication("gh", Set.of(), DAY, DAY);

    assertThat(
            DuplicateRule.compatible(
                combined, new Publication("GH", combined.pdfHashes(), DAY, DAY)))
        .isTrue();
    assertThat(
            DuplicateRule.compatible(combined, new Publication("gh", Set.of("다른 공고문"), DAY, DAY)))
        .isFalse();
    assertThat(
            DuplicateRule.compatible(
                combined, new Publication("gh", Set.of("49형·59형", "별도 첨부"), DAY, DAY)))
        .isFalse();
    assertThat(DuplicateRule.compatible(unknown, unknown)).isFalse();
    Publication missing = new Publication("myhome", Set.of(), DAY, DAY);
    assertThat(DuplicateRule.compatible(unknown, missing)).isFalse();
    assertThat(DuplicateRule.needsReview(unknown, missing)).isTrue();
  }

  @Test
  void 출처가_달라도_모집_대상과_주택형_원문을_모두_검사한다() {
    var youth =
        new Identity(
            "LH", DAY, "예시 행복주택 청년 16A 예비입주자 모집", Set.of("47150"), Set.of("예시 행복주택"), "행복주택");
    var senior =
        new Identity(
            "한국토지주택공사",
            DAY,
            "예시 행복주택 고령자 26A 예비입주자 모집",
            Set.of("47150"),
            Set.of("예시 행복주택"),
            "행복주택");
    assertThat(DuplicateRule.likelySame(youth, senior)).isFalse();

    var a = new Publication("lh", Set.of("pdf"), DAY, DAY, Set.of("16a"), Set.of("청년"));
    var b = new Publication("myhome", Set.of("pdf"), DAY, DAY, Set.of("26a"), Set.of("청년"));
    var c = new Publication("myhome", Set.of("pdf"), DAY, DAY, Set.of("16a"), Set.of("고령자"));
    var other = new Publication("myhome", Set.of("other"), DAY, DAY);
    assertThat(DuplicateRule.compatible(a, b)).isFalse();
    assertThat(DuplicateRule.compatible(a, c)).isFalse();
    assertThat(DuplicateRule.compatible(a, other)).isFalse();
    assertThat(DuplicateRule.needsReview(a, other)).isTrue();
    assertThat(DuplicateRule.compatible(a, new Publication("myhome", a.pdfHashes(), DAY, DAY)))
        .isTrue();
  }

  @Test
  void 기관_공고일_제목_지역이_모두_같으면_같은_공고다() {
    Identity sameWithSpacing =
        new Identity(
            "서울특별시  서초구청", DAY, "서초구 서리풀 청년아트타운 (잔여세대) 입주자 모집 공고", Set.of("11650", "11680"));

    assertThat(DuplicateRule.likelySame(BASE, sameWithSpacing)).isTrue();
  }

  @Test
  void 하나라도_다르면_같은_공고가_아니다() {
    assertThat(
            DuplicateRule.likelySame(BASE, new Identity("SH", DAY, BASE.title(), Set.of("11650"))))
        .isFalse();
    assertThat(
            DuplicateRule.likelySame(
                BASE,
                new Identity(
                    BASE.publisher(),
                    DAY.plusDays(DuplicateRule.WINDOW_DAYS + 1),
                    BASE.title(),
                    Set.of("11650"))))
        .isFalse();
    assertThat(
            DuplicateRule.likelySame(
                BASE, new Identity(BASE.publisher(), DAY, BASE.title() + " 2차", Set.of("11650"))))
        .isFalse();
    assertThat(
            DuplicateRule.likelySame(
                BASE, new Identity(BASE.publisher(), DAY, BASE.title(), Set.of("11680"))))
        .isFalse();
  }

  @Test
  void 공고일이나_기관을_모르면_후보로_보지_않는다() {
    assertThat(
            DuplicateRule.likelySame(
                new Identity(null, DAY, BASE.title(), Set.of()),
                new Identity(null, DAY, BASE.title(), Set.of())))
        .isFalse();
    assertThat(
            DuplicateRule.likelySame(
                BASE, new Identity(BASE.publisher(), null, BASE.title(), Set.of("11650"))))
        .isFalse();
  }

  @Test
  void 둘_다_지역을_모르면_지역은_보지_않는다() {
    Identity a = new Identity("LH", DAY, "행복주택 입주자 모집", Set.of());
    Identity b = new Identity("LH", DAY, "행복주택 입주자 모집", Set.of());

    assertThat(DuplicateRule.likelySame(a, b)).isTrue();
    assertThat(DuplicateRule.likelySame(a, new Identity("LH", DAY, a.title(), Set.of("11650"))))
        .isFalse();
  }

  @Test
  void 공고일이_한_달_안이면_같은_공고다() {
    assertThat(
            DuplicateRule.likelySame(
                BASE,
                new Identity(
                    BASE.publisher(),
                    DAY.plusDays(DuplicateRule.WINDOW_DAYS),
                    BASE.title(),
                    Set.of("11650"))))
        .isTrue();
  }

  @Test
  void 제목_형식이_달라도_단지_이름이_같으면_같은_공고다() {
    // 기관 게시판과 LH 마이홈은 제목 형식이 달라요(「부산 ○○ 행복주택」 / 「○○ 행복주택 입주자 모집공고」)
    Identity board =
        new Identity("부산도시공사", DAY, "명지 행복주택 입주자 모집공고", Set.of("26440"), Set.of("명지 행복주택"), "행복주택");
    Identity api =
        new Identity(
            "부산도시공사", DAY.plusDays(2), "부산 명지 행복주택", Set.of("26440"), Set.of("명지행복주택"), "행복주택");
    assertThat(DuplicateRule.likelySame(board, api)).isTrue();
    // 회차가 다르거나 공급 유형이 다르면 다른 공고
    Identity second =
        new Identity(
            "부산도시공사", DAY, "명지 행복주택 2차 입주자 모집공고", Set.of("26440"), Set.of("명지 행복주택"), "행복주택");
    assertThat(DuplicateRule.likelySame(board, second)).isFalse();
    Identity extra =
        new Identity(
            "부산도시공사", DAY, "명지 행복주택 추가 입주자 모집공고", Set.of("26440"), Set.of("명지 행복주택"), "행복주택");
    assertThat(DuplicateRule.likelySame(board, extra)).isFalse();
    Identity sale =
        new Identity("부산도시공사", DAY, "명지 행복주택 입주자 모집공고", Set.of("26440"), Set.of("명지 행복주택"), "분양주택");
    assertThat(DuplicateRule.likelySame(board, sale)).isFalse();
    // 단지 이름도 제목도 다르면 다른 공고
    Identity other =
        new Identity("부산도시공사", DAY, "다대 국민임대 모집공고", Set.of("26440"), Set.of("다대 국민임대"), "행복주택");
    assertThat(DuplicateRule.likelySame(board, other)).isFalse();
  }

  @Test
  void 기관_정식_명칭과_약칭은_같은_기관이다() {
    // 실측 2026-10-21: LH 청약 게시판과 마이홈의 같은 공고가 기관 표기만 달랐어요
    LocalDate day = LocalDate.of(2026, 9, 30);
    Identity board =
        new Identity(
            "LH 경남지역본부", day, "양산 삼성파크빌 국민임대 입주자 선착순 모집", Set.of("48330"), Set.of("삼성파크빌"), "국민임대");
    Identity myhome =
        new Identity(
            "한국토지주택공사 경남지역본부", day, board.title(), Set.of("48330"), Set.of("삼성파크빌"), "국민임대");
    Identity withoutPrefix =
        new Identity("경남지역본부", day, board.title(), Set.of("48330"), Set.of("삼성파크빌"), "국민임대");
    assertThat(DuplicateRule.likelySame(board, myhome)).isTrue();
    assertThat(DuplicateRule.likelySame(board, withoutPrefix)).isTrue();
    assertThat(
            DuplicateRule.likelySame(
                board,
                new Identity("SH", day, board.title(), Set.of("48330"), Set.of("삼성파크빌"), "국민임대")))
        .isFalse();
  }

  @Test
  void 단지_이름이_한쪽에_포함돼도_같은_단지다() {
    LocalDate day = LocalDate.of(2026, 8, 25);
    Identity a =
        new Identity(
            "광주전남지역본부",
            day,
            "빛가람LH3단지 잔여세대 일반매각 공고",
            Set.of("12170"),
            Set.of("광주전남혁신 빛가람LH3단지"),
            "잔여세대 일반매각");
    Identity b =
        new Identity(
            "광주전남지역본부",
            day.plusDays(3),
            "광주전남혁신 빛가람 LH3단지 잔여세대 일반매각",
            Set.of("12170"),
            Set.of("빛가람LH3단지"),
            "잔여세대 일반매각");
    assertThat(DuplicateRule.likelySame(a, b)).isTrue();
    // 실측: 같은 단지라도 공고일이 50일 차이 나는 재공고는 다른 공고
    assertThat(
            DuplicateRule.likelySame(
                a,
                new Identity(
                    b.publisher(),
                    day.plusDays(50),
                    b.title(),
                    b.sigunguCodes(),
                    b.complexNames(),
                    b.supplyType())))
        .isFalse();
  }
}
