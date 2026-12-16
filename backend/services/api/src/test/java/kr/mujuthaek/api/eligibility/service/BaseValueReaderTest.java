package kr.mujuthaek.api.eligibility.service;

import static org.assertj.core.api.Assertions.assertThat;
import static org.mockito.Mockito.mock;
import static org.mockito.Mockito.when;

import java.time.Clock;
import java.time.Instant;
import java.time.LocalDate;
import java.time.ZoneOffset;
import java.util.List;
import java.util.Map;
import java.util.Optional;
import kr.mujuthaek.api.eligibility.domain.BaseValue;
import kr.mujuthaek.api.eligibility.repository.BaseValueRepository;
import kr.mujuthaek.api.eligibility.repository.CriteriaStore;
import kr.mujuthaek.api.eligibility.repository.CriteriaStore.CriteriaRow;
import kr.mujuthaek.api.eligibility.repository.LoanProductStore;
import kr.mujuthaek.api.eligibility.rule.BaseValueKind;
import org.junit.jupiter.api.Test;
import tools.jackson.databind.json.JsonMapper;

/** 기준값 읽기: 소득 기준은 가구원 수 표에서, 자산 기준은 한 칸. 실제 DB·마이그레이션 값은 BaseValueMigrationTest에서 봐요. */
class BaseValueReaderTest {

  private final BaseValueRepository repository = mock(BaseValueRepository.class);
  private final CriteriaStore store = mock(CriteriaStore.class);
  private final CriteriaService criteria =
      new CriteriaService(
          store,
          mock(LoanProductStore.class),
          JsonMapper.builder().build(),
          Clock.fixed(Instant.parse("2026-12-15T00:00:00Z"), ZoneOffset.UTC));
  private final BaseValueReader reader = new BaseValueReader(repository, criteria);

  private static BaseValue row(int householdSize, long amountWon) {
    BaseValue value = mock(BaseValue.class);
    when(value.householdSize()).thenReturn(householdSize);
    when(value.amountWon()).thenReturn(amountWon);
    return value;
  }

  @Test
  void incomeIsLookedUpByHouseholdSize() {
    when(store.find("MEDIAN_INCOME", 2026))
        .thenReturn(
            Optional.of(
                new CriteriaRow(
                    "MEDIAN_INCOME",
                    2026,
                    LocalDate.of(2026, 1, 1),
                    "{\"monthlyWon\":{\"2\":150,\"6\":350,\"7\":400}}")));
    assertThat(reader.find(BaseValueKind.MEDIAN_INCOME, 2026, "", 2)).hasValue(150);
    assertThat(reader.find(BaseValueKind.MEDIAN_INCOME, 2026, "", 8)).hasValue(450);
    assertThat(reader.find(BaseValueKind.MEDIAN_INCOME, 2026, "영구임대", 2)).isEmpty();
    assertThat(reader.find(BaseValueKind.URBAN_WORKER_INCOME, 2026, "", 1)).isEmpty();
  }

  @Test
  void explicitReferenceReadsOnlyThePublishedTableForNextYear() {
    when(store.baseIncome(List.of("MEDIAN_INCOME"), 2027)).thenReturn(Map.of("1", 100L));
    when(store.find("MEDIAN_INCOME", 2027))
        .thenReturn(
            Optional.of(
                new CriteriaRow(
                    "MEDIAN_INCOME",
                    2027,
                    LocalDate.of(2027, 1, 1),
                    "{\"monthlyWon\":{\"1\":200}}")));
    assertThat(reader.find(BaseValueKind.MEDIAN_INCOME, 2027, "", 1)).hasValue(100);
    assertThat(criteria.benchmarks().monthlyWon("MEDIAN_INCOME", 2027, 1)).isNull();
  }

  @Test
  void onlyBenchmarksCanSubstituteAnotherIncomeTable() {
    when(store.baseIncome(List.of("URBAN_WORKER_INCOME"), 2026)).thenReturn(Map.of("1", 300L));
    assertThat(reader.find(BaseValueKind.URBAN_WORKER_AVERAGE_INCOME, 2026, "", 1)).isEmpty();
    assertThat(criteria.benchmarks().monthlyWon("URBAN_WORKER_AVERAGE_INCOME", 2026, 1))
        .isEqualTo(300L);
  }

  @Test
  void assetIsOneValuePerProgram() {
    List<BaseValue> rows = List.of(row(0, 45_630_000));
    when(repository.findByKindAndYearAndProgram(BaseValueKind.CAR_VALUE, 2026, "국민임대"))
        .thenReturn(rows);
    assertThat(reader.find(BaseValueKind.CAR_VALUE, 2026, "국민임대", 0)).hasValue(45_630_000);
    assertThat(reader.find(BaseValueKind.CAR_VALUE, 2026, "행복주택", 0)).isEmpty();
  }
}
