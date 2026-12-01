package kr.mujuthaek.api.traffic.log.enums;

public enum IpSaltSource {
  CONFIGURED,
  DERIVED_FROM_JWT_SECRET,
  RANDOM_PER_PROCESS
}
