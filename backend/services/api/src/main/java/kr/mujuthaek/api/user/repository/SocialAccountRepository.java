package kr.mujuthaek.api.user.repository;

import java.util.*;
import kr.mujuthaek.api.user.domain.*;
import kr.mujuthaek.api.user.domain.enums.SocialProvider;
import org.springframework.data.jpa.repository.JpaRepository;

public interface SocialAccountRepository extends JpaRepository<SocialAccount, UUID> {

  Optional<SocialAccount> findByProviderAndProviderUserId(SocialProvider provider, String providerUserId);

  List<SocialAccount> findByUserIdOrderByCreatedAt(UUID userId);
}
