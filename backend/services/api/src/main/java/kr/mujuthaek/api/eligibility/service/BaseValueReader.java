package kr.mujuthaek.api.eligibility.service;

import java.util.OptionalLong;
import kr.mujuthaek.api.eligibility.domain.BaseValue;
import kr.mujuthaek.api.eligibility.repository.BaseValueRepository;
import kr.mujuthaek.api.eligibility.rule.BaseValueKind;
import kr.mujuthaek.api.eligibility.rule.BaseValues;
import org.springframework.stereotype.Component;

/** 판정 코드(rule)에 기준값을 DB에서 읽어 줘요. */
@Component
class BaseValueReader implements BaseValues {

  private final BaseValueRepository repository;
  private final CriteriaService criteria;

  BaseValueReader(BaseValueRepository repository, CriteriaService criteria) {
    this.repository = repository;
    this.criteria = criteria;
  }

  @Override
  public OptionalLong find(BaseValueKind kind, int year, String program, int householdSize) {
    if (kind.byHouseholdSize()) {
      if (!"".equals(program)) {
        return OptionalLong.empty();
      }

      Long monthly = criteria.incomeForReference(kind.name(), year, householdSize);

      return monthly == null ? OptionalLong.empty() : OptionalLong.of(monthly);
    }

    return repository.findByKindAndYearAndProgram(kind, year, program).stream()
        .mapToLong(BaseValue::amountWon)
        .findFirst();
  }
}
