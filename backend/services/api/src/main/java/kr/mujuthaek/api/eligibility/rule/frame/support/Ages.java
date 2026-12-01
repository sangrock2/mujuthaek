package kr.mujuthaek.api.eligibility.rule.frame.support;

import java.time.*;

// 만 나이: 그날까지 생일이 지났는지까지 본 나이
public final class Ages {

  private Ages() {}

  public static int on(LocalDate birthDate, LocalDate day) {
    return Period.between(birthDate, day).getYears();
  }
}
