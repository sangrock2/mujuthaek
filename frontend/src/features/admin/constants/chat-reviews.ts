import type { ChatMessageStatus, ChatReportReason } from "@/features/admin/mocks/admin-chat";

export const CHAT_REVIEW_STATUS = {
  PENDING: "PENDING",
  KEPT_HIDDEN: "KEPT_HIDDEN",
  RESTORED: "RESTORED",
} as const;

export type ChatReviewStatus = (typeof CHAT_REVIEW_STATUS)[keyof typeof CHAT_REVIEW_STATUS];

export const CHAT_REVIEW_TABS: { key: ChatReviewStatus; label: string }[] = [
  { key: CHAT_REVIEW_STATUS.PENDING, label: "검토 전" },
  { key: CHAT_REVIEW_STATUS.KEPT_HIDDEN, label: "가림 유지" },
  { key: CHAT_REVIEW_STATUS.RESTORED, label: "다시 보임" },
];

export const REASON: Record<ChatReportReason, string> = {
  AD: "광고",
  ABUSE: "욕설",
  PRIVACY: "개인정보 노출",
  FALSE_INFO: "허위 정보",
  ETC: "기타",
};

export const MESSAGE: Record<ChatMessageStatus, { label: string; cls: string }> = {
  VISIBLE: { label: "지금 보이는 글", cls: "bg-ok-bg text-ok-text" },
  HIDDEN_REPORTED: { label: "신고 3건으로 자동 가림", cls: "bg-check-bg text-check-text" },
  HIDDEN_ADMIN: { label: "관리자가 가림", cls: "bg-fill text-text" },
  DELETED: { label: "작성자가 지운 글", cls: "bg-fill text-text-sub" },
};
