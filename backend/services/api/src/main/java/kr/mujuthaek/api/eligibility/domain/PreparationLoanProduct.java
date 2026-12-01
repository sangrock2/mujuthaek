package kr.mujuthaek.api.eligibility.domain;

import jakarta.persistence.*;
import java.math.BigDecimal;
import java.util.*;
import kr.mujuthaek.api.eligibility.rule.PrepareCost.LoanProduct;

@Entity
@Table(schema = "eligibility", name = "loan_products")
public class PreparationLoanProduct {

  @Id private String code;

  private String name;
  private long maxAmountWon;
  private BigDecimal depositRatio;
  private Long maxAnnualIncomeWon;
  private Long maxTotalAssetsWon;
  private Integer minAge;
  private Integer maxAge;

  @Column(columnDefinition = "text[]")
  private String[] targetGroups;

  private boolean enabled;

  protected PreparationLoanProduct() {}

  public LoanProduct toLoanProduct() {
    return new LoanProduct(code, name, maxAmountWon, depositRatio, maxAnnualIncomeWon, maxTotalAssetsWon, minAge, maxAge,
        targetGroups == null ? List.of() : Arrays.asList(targetGroups.clone()));
  }
}
