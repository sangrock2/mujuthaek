package kr.mujuthaek.api.eligibility.repository;

import java.util.List;
import kr.mujuthaek.api.eligibility.domain.PreparationLoanProduct;
import org.springframework.data.repository.Repository;

public interface PreparationLoanProductRepository extends Repository<PreparationLoanProduct, String> {

  List<PreparationLoanProduct> findByEnabledTrueOrderByCode();
}
