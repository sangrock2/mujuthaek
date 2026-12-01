package kr.mujuthaek.api.traffic.log.classification;

// 요청을 보낸 쪽
public enum RequestClient {
  HUMAN,
  SEARCH_BOT,
  PREVIEW_BOT,
  TOOL,
  MONITOR,
  UNKNOWN
}
