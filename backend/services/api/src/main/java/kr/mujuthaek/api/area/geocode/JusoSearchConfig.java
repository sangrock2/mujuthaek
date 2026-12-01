package kr.mujuthaek.api.area.geocode;

import kr.mujuthaek.api.area.geocode.config.*;
import org.springframework.boot.context.properties.EnableConfigurationProperties;
import org.springframework.context.annotation.Configuration;

@Configuration
@EnableConfigurationProperties({JusoSearchProperties.class, JusoCoordProperties.class})
class JusoSearchConfig {}
