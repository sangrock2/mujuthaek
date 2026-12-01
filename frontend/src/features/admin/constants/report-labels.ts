import type { ReportStatus } from "@/features/admin/mocks/admin";

export const reportTargetLabel: Record<string, string> = {
  NOTICE: "공고",
  BENEFIT: "혜택 정책",
  PROGRAM: "창업지원·사업공간",
  GENERAL: "일반 제보",
};

export const generalKindLabel: Record<string, string> = {
  MISSING_NOTICE: "빠진 공고·정책",
  WRONG_INFO: "틀린 정보",
  APP_ERROR: "화면 오류",
  ETC: "기타",
};

export const STATUS: Record<string, ReportStatus> = { NEW: "new", DOING: "doing", DONE: "done" };

export const REPORT_STATUS_API: Record<ReportStatus, string> = {
  new: "NEW",
  doing: "DOING",
  done: "DONE",
};
