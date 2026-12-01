"use client";

import { useSyncExternalStore } from "react";
import { recentSearchCount, recentSearchSaving, subscribeRecent } from "@/features/search/recent";
import { daysLeft } from "@/features/conditions/format";
import { DEVICE_TTL_MS } from "@/features/conditions/store";
import { useConditionSummary } from "@/features/conditions/useConditionSummary";
import { cn } from "@/shared/lib/cn";

// 이 기기에 저장한 조건의 상태: 없음 · 이 기기 · N일 뒤 삭제 · 이번 탭에서만
export function useDeviceStatus() {
  const conditions = useConditionSummary();

  if (conditions.status !== "ready" || !conditions.hasConditions) {
    return "없음";
  }

  return conditions.savedAt
    ? `이 기기 · ${daysLeft(conditions.savedAt, DEVICE_TTL_MS)}일 뒤 삭제`
    : "이번 탭에서만";
}

// 이 기기에 조건 저장 토글의 설명 (켜짐 · 꺼짐)
export const saveOnDeviceNote = (on: boolean) =>
  on
    ? "나이·지역·가족·주택 조건을 30일 동안 이 기기에만 저장해요. 로그아웃하거나 탈퇴하면 지워요"
    : "이 탭의 저장소에 임시 보관해요. 저장한 조건 지우기로 삭제할 수 있어요";

// 「저장된 정보」: 어떤 정보가 어디에 저장되는지 (웹·모바일 내 정보 공통)
export function StoredInfoList({ compact }: { compact?: boolean }) {
  const device = useDeviceStatus();
  const searchSaving = useSyncExternalStore(subscribeRecent, recentSearchSaving, () => true);
  const searches = useSyncExternalStore(subscribeRecent, recentSearchCount, () => 0);
  const rows: [string, string, boolean?][] = [
    ["나이 · 지역 · 가족 · 주택 조건", device],
    ["소득 · 자산 · 순위 세부 조건", "저장 안 함", true],
    ["최근 검색어", !searchSaving ? "저장 꺼짐" : searches ? `이 기기 · ${searches}개` : "없음"],
    ["관심 공고 · 관심 조건 · 알림 설정", "계정에 저장"],
    ["신청 준비 상태 · 내 할 일 · 서류 체크 · 제출 표시", "계정에 저장"],
  ];

  return (
    <div className="flex flex-col">
      <span className={cn("mb-[4px] font-extrabold", compact ? "text-[15px]" : "text-[16px]")}>
        저장된 정보
      </span>
      {rows.map(([label, value, accent], i) => (
        <div
          key={label}
          className={cn(
            "flex justify-between gap-[12px] py-[12px]",
            compact ? "text-[14px]" : "text-[15px]",
            i < rows.length - 1 && "border-line-soft border-b border-solid",
          )}
        >
          <span>{label}</span>
          <span className={cn("flex-none font-bold", accent && "text-brand-strong")}>{value}</span>
        </div>
      ))}
    </div>
  );
}
