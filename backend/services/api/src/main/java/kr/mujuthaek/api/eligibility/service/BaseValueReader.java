package kr.mujuthaek.api.eligibility.service;

import java.util.*;
import java.util.stream.Collectors;
import kr.mujuthaek.api.eligibility.domain.BaseValue;
import kr.mujuthaek.api.eligibility.repository.BaseValueRepository;
import kr.mujuthaek.api.eligibility.rule.*;
import kr.mujuthaek.api.eligibility.rule.enums.BaseValueKind;
import lombok.*;
import org.springframework.stereotype.Component;

// 판정 코드(rule)에 기준값을 DB에서 읽어 줘요
@RequiredArgsConstructor(access = AccessLevel.PACKAGE)
@Component
class BaseValueReader implements BaseValues {

  private final BaseValueRepository repository;

  @Override
  public OptionalLong find(BaseValueKind kind, int year, String program, int householdSize) {
    var rows = repository.findByKindAndYearAndProgram(kind, year, program);

    if (!kind.byHouseholdSize()) {
      return rows.stream().mapToLong(BaseValue::amountWon).findFirst();
    }

    Map<Integer, Long> table = rows.stream().collect(Collectors.toMap(BaseValue::householdSize, BaseValue::amountWon));

    return BaseValues.byHouseholdSize(table, householdSize);
  }
}
