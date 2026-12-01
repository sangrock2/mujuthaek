package kr.mujuthaek.api.eligibility.repository;

import java.util.*;
import javax.sql.DataSource;
import kr.mujuthaek.api.TestDatabase;
import kr.mujuthaek.api.eligibility.domain.PreparationLoanProduct;
import org.hibernate.boot.model.naming.PhysicalNamingStrategySnakeCaseImpl;
import org.springframework.data.jpa.repository.support.JpaRepositoryFactory;
import org.springframework.orm.jpa.*;
import org.springframework.orm.jpa.persistenceunit.PersistenceManagedTypes;
import org.springframework.orm.jpa.vendor.HibernateJpaVendorAdapter;

public final class LoanProductJpaFixture implements AutoCloseable {

  private final LocalContainerEntityManagerFactoryBean factory = new LocalContainerEntityManagerFactoryBean();
  private final LoanProductStore store;

  public LoanProductJpaFixture(DataSource dataSource) {
    factory.setDataSource(dataSource);
    factory.setJpaVendorAdapter(new HibernateJpaVendorAdapter());
    factory.setManagedTypes(PersistenceManagedTypes.of(PreparationLoanProduct.class.getName()));
    factory.setJpaPropertyMap(Map.of("hibernate.physical_naming_strategy", PhysicalNamingStrategySnakeCaseImpl.class.getName()));
    factory.afterPropertiesSet();

    var entities = SharedEntityManagerCreator.createSharedEntityManager(Objects.requireNonNull(factory.getObject()));
    store = new LoanProductStore(new JpaRepositoryFactory(entities).getRepository(PreparationLoanProductRepository.class));
  }

  public static LoanProductStore sharedStore() {
    return Shared.FIXTURE.store();
  }

  public LoanProductStore store() {
    return store;
  }

  @Override
  public void close() {
    factory.destroy();
  }

  private static final class Shared {
    private static final LoanProductJpaFixture FIXTURE = new LoanProductJpaFixture(TestDatabase.dataSource());
  }
}
