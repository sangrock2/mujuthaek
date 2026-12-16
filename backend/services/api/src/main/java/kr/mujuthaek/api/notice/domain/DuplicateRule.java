package kr.mujuthaek.api.notice.domain;

import java.text.Normalizer;
import java.time.LocalDate;
import java.time.temporal.ChronoUnit;
import java.util.Collections;
import java.util.List;
import java.util.Locale;
import java.util.Set;
import java.util.TreeSet;
import java.util.regex.Matcher;
import java.util.regex.Pattern;

// 공개 시점과 기존 공고 재검사에서 같은 기준으로 모집 범위와 원문을 비교해요
public final class DuplicateRule {

  public static final int WINDOW_DAYS = 30;

  public static final String REASON = "SAME_PUBLISHER_NAME_ROUND_REGION_WITHIN_30_DAYS";

  private static final Pattern ROUND =
      Pattern.compile(
          "(\\d+)\\s*차|추가|잔여|예비|재공고|수시|재모집|자격\\s*완화|(?<![a-z])(?:i{1,3}|iv|vi{0,3}|ix|x)(?![a-z])");

  private static final Pattern TARGET = Pattern.compile("청년|고령자|대학생|신혼|신생아|다자녀|한부모|수급자|장애인");
  private static final Pattern UNIT =
      Pattern.compile("(?<![0-9a-z])\\d{1,3}(?:[a-z]\\d?|형)(?![0-9a-z])");

  private DuplicateRule() {}

  public record Identity(
      String publisher,
      LocalDate announcedOn,
      String title,
      Set<String> sigunguCodes,
      Set<String> complexNames,
      String supplyType) {

    public Identity(
        String publisher, LocalDate announcedOn, String title, Set<String> sigunguCodes) {
      this(publisher, announcedOn, title, sigunguCodes, Set.of(), null);
    }
  }

  public record Publication(
      String sourceCode,
      Set<String> pdfHashes,
      LocalDate applyStart,
      LocalDate applyEnd,
      Set<String> housingTypes,
      Set<String> targets) {
    public Publication(
        String sourceCode, Set<String> pdfHashes, LocalDate applyStart, LocalDate applyEnd) {
      this(sourceCode, pdfHashes, applyStart, applyEnd, Set.of(), Set.of());
    }
  }

  // 출처가 달라도 모집 범위가 일치하고 원문 전체가 동일한 경우에만 자동으로 합쳐요
  public static boolean compatible(Publication a, Publication b) {
    return matchingScope(a, b) && !a.pdfHashes().isEmpty() && a.pdfHashes().equals(b.pdfHashes());
  }

  public static boolean needsReview(Publication a, Publication b) {
    return matchingScope(a, b)
        && !compatible(a, b)
        && a.sourceCode() != null
        && !a.sourceCode().isBlank()
        && b.sourceCode() != null
        && !b.sourceCode().isBlank()
        && !a.sourceCode().equalsIgnoreCase(b.sourceCode());
  }

  private static boolean matchingScope(Publication a, Publication b) {
    return !endsBefore(a, b)
        && !endsBefore(b, a)
        && !conflict(a.housingTypes(), b.housingTypes())
        && !conflict(a.targets(), b.targets());
  }

  private static boolean conflict(Set<String> a, Set<String> b) {
    return !a.isEmpty() && !b.isEmpty() && !a.equals(b);
  }

  private static boolean endsBefore(Publication a, Publication b) {
    return a.applyEnd() != null && b.applyStart() != null && a.applyEnd().isBefore(b.applyStart());
  }

  public static boolean likelySame(Identity a, Identity b) {
    String issuer = publisher(a.publisher());
    if (issuer.isEmpty()
        || !issuer.equals(publisher(b.publisher()))
        || a.announcedOn() == null
        || b.announcedOn() == null
        || Math.abs(ChronoUnit.DAYS.between(a.announcedOn(), b.announcedOn())) > WINDOW_DAYS) {
      return false;
    }

    String title = normalize(a.title());
    boolean sameTitle = !title.isEmpty() && title.equals(normalize(b.title()));
    Set<String> leftNames = names(a.complexNames());
    Set<String> rightNames = names(b.complexNames());
    boolean bothNamed = !leftNames.isEmpty() && !rightNames.isEmpty();

    if (bothNamed ? !sameComplex(leftNames, rightNames) : !sameTitle) {
      return false;
    }

    // 공급 유형만 단지명으로 들어온 경우에는 서로 다른 제목을 연결할 근거가 없어요
    if (!sameTitle
        && (onlySupplyType(leftNames, a.supplyType())
            || onlySupplyType(rightNames, b.supplyType()))) {
      return false;
    }

    if (conflict(markers(a.title(), TARGET), markers(b.title(), TARGET))
        || conflict(markers(a.title(), UNIT), markers(b.title(), UNIT))
        || !rounds(a.title()).equals(rounds(b.title()))) {
      return false;
    }
    if (a.supplyType() != null
        && b.supplyType() != null
        && !normalize(a.supplyType()).equals(normalize(b.supplyType()))) {
      return false;
    }
    Set<String> left = a.sigunguCodes();
    Set<String> right = b.sigunguCodes();
    if (left.isEmpty() && right.isEmpty()) {
      return true;
    }
    return !Collections.disjoint(left, right);
  }

  // 출처별로 다르게 표기한 공급 기관의 정식 명칭과 약칭
  private static final java.util.Map<String, String> PUBLISHER_ALIASES =
      java.util.Map.of(
          "한국토지주택공사", "lh",
          "토지주택공사", "lh",
          "서울주택도시공사", "sh",
          "경기주택도시공사", "gh");

  // 정식 명칭을 약칭으로 바꾸고 지역본부 앞의 기관 약칭은 생략해요
  public static String publisher(String text) {
    String p = normalize(text);
    // 긴 이름부터 바꿔요(「한국토지주택공사」를 「토지주택공사」보다 먼저)
    List<String> names =
        PUBLISHER_ALIASES.keySet().stream()
            .sorted(java.util.Comparator.comparingInt(String::length).reversed())
            .toList();
    for (String name : names) {
      p = p.replace(name, PUBLISHER_ALIASES.get(name));
    }
    for (String prefix : List.of("lh", "sh", "gh")) {
      if (p.startsWith(prefix) && p.length() > prefix.length() && p.endsWith("본부")) {
        return p.substring(prefix.length());
      }
    }
    return p;
  }

  // 여러 단지를 한꺼번에 모집하는 공고는 단지 한 곳만 겹쳐도 같은 모집으로 오인할 수 있어요
  // 한 단지에 한해서만 지역 접두어를 생략한 표기를 허용해요
  private static boolean sameComplex(Set<String> left, Set<String> right) {
    if (left.equals(right)) {
      return true;
    }
    if (left.size() != 1 || right.size() != 1) {
      return false;
    }

    String a = left.iterator().next();
    String b = right.iterator().next();

    String shorter = a.length() < b.length() ? a : b;
    String longer = a.length() < b.length() ? b : a;
    if (shorter.length() < 4 || !longer.endsWith(shorter)) {
      return false;
    }

    // 11단지에서 첫 숫자를 잘라 1단지로 보는 일을 막아요
    int boundary = longer.length() - shorter.length();

    return !Character.isDigit(shorter.charAt(0)) || !Character.isDigit(longer.charAt(boundary - 1));
  }

  private static boolean onlySupplyType(Set<String> names, String supplyType) {
    return names.size() == 1 && names.contains(normalize(supplyType));
  }

  // 비교할 수 있는 단지·건물 이름만 남겨요
  private static Set<String> names(Set<String> names) {
    Set<String> out = new TreeSet<>();
    for (String name : names) {
      String n = normalize(name);
      if (n.length() >= 2) {
        out.add(n);
      }
    }
    return out;
  }

  private static Set<String> markers(String title, Pattern pattern) {
    Set<String> values = new TreeSet<>();
    Matcher matcher = pattern.matcher(title == null ? "" : fold(title));
    while (matcher.find()) {
      values.add(matcher.group());
    }

    return values;
  }

  // 제목에서 모집 회차와 유형을 구분하는 표현을 추려요
  static Set<String> rounds(String title) {
    Set<String> out = new TreeSet<>();
    if (title == null) {
      return out;
    }
    Matcher m = ROUND.matcher(fold(title));
    while (m.find()) {
      out.add(m.group(1) != null ? m.group(1) + "차" : normalize(m.group()));
    }
    return out;
  }

  // 띄어쓰기·괄호·기호를 제외하고 글자와 숫자만 비교해요
  public static String normalize(String text) {
    if (text == null) {
      return "";
    }
    StringBuilder out = new StringBuilder();
    fold(text).codePoints().filter(Character::isLetterOrDigit).forEach(c -> out.appendCodePoint(c));
    return out.toString();
  }

  // 기호를 제거하기 전에 Ⅰ·Ⅱ 같은 로마 숫자를 I·II로 변환해 공급 유형을 구분해요
  private static String fold(String text) {
    return Normalizer.normalize(text, Normalizer.Form.NFKC).toLowerCase(Locale.ROOT);
  }
}
