package kr.mujuthaek.api.eligibility.repository;

import java.util.List;
import kr.mujuthaek.api.eligibility.domain.PreparationLoanProduct;
import kr.mujuthaek.api.eligibility.rule.PrepareCost.LoanProduct;
import lombok.RequiredArgsConstructor;
import org.springframework.stereotype.Repository;

// eligibility.loan_products 읽기 (쓰고 있는 상품만)
@RequiredArgsConstructor
@Repository
public class LoanProductStore {

  private final PreparationLoanProductRepository products;

  public List<LoanProduct> enabled() {
    return products.findByEnabledTrueOrderByCode().stream().map(PreparationLoanProduct::toLoanProduct).toList();
  }
}
