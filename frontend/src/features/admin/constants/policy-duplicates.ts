import type { DuplicateSide } from "@/features/admin/mocks/admin-duplicates";

export const DUPLICATE_STATUS = {
  PENDING: "PENDING",
  KEPT_BOTH: "KEPT_BOTH",
  HIDDEN: "HIDDEN",
} as const;

export type DuplicateStatus = (typeof DUPLICATE_STATUS)[keyof typeof DUPLICATE_STATUS];

export const DUPLICATE_TABS: {
  key: DuplicateStatus;
  label: string;
  count: "pending" | "keptBoth" | "hidden";
}[] = [
  { key: DUPLICATE_STATUS.PENDING, label: "확인 전", count: "pending" },
  { key: DUPLICATE_STATUS.KEPT_BOTH, label: "둘 다 둠", count: "keptBoth" },
  { key: DUPLICATE_STATUS.HIDDEN, label: "나중 것 숨김", count: "hidden" },
];

export const FIELD: Record<DuplicateSide["field"], string> = {
  STARTUP_SUPPORT: "사업 지원",
  SPACE_RECRUITMENT: "입주 모집",
};
