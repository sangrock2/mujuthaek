package kr.mujuthaek.api.eligibility.service;

import java.time.*;
import kr.mujuthaek.api.eligibility.rule.SubscriptionScore;
import lombok.RequiredArgsConstructor;
import org.springframework.stereotype.Service;

// 청약 가점 계산. 입력은 저장하지 않아요
@RequiredArgsConstructor
@Service
public class SubscriptionScoreService {

  private final Clock clock;

  public SubscriptionScore.Score score(SubscriptionScore.Input applicant, LocalDate referenceDate) {
    return SubscriptionScore.calculate(applicant, referenceDate == null ? LocalDate.now(clock) : referenceDate);
  }
}
