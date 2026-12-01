package kr.mujuthaek.api.notice.client;

import kr.mujuthaek.api.notice.client.config.ExtractionReviewProperties;
import org.springframework.boot.context.properties.EnableConfigurationProperties;
import org.springframework.context.annotation.Configuration;

@Configuration
@EnableConfigurationProperties(ExtractionReviewProperties.class)
class ExtractionReviewConfig {}
