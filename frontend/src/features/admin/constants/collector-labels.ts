export const RUN_KO: Record<string, string> = {
  SUCCESS: "성공",
  FAILED: "실패",
  RUNNING: "수집 중",
  PARTIAL: "일부 실패",
};

export const POLICY_SOURCES = new Set([
  "youth",
  "bizinfo",
  "kstartup",
  "gov24",
  "bokjiro_central",
  "bokjiro_local",
]);

export const AREA: Record<string, string> = {
  lh: "주거 · 전국",
  sh: "주거 · 서울",
  gh: "주거 · 경기",
  ih: "주거 · 인천",
  bmc: "주거 · 부산",
  dcco: "주거 · 대전",
  dudc: "주거 · 대구",
  gbdc: "주거 · 경북",
  gndc: "주거 · 경남",
  umca: "주거 · 울산",
  soco: "주거 · 서울 청년안심주택",
  youth: "청년정책 · 전국",
  bizinfo: "창업 · 전국",
  kstartup: "창업 · 전국",
  gov24: "혜택 · 전국",
  bokjiro_central: "복지 · 중앙부처",
  bokjiro_local: "복지 · 지자체",
};
