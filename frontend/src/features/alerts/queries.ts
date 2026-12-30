"use client";

// 관리자 알림 지표: 눌러서 이동한 알림은 「눌렀어요」로 남겨요
import { refreshAfterWrite } from "@/shared/lib/queryWrites";
import { markAlertClicked } from "@/features/alerts/api";
import { useMemo, useState } from "react";
import { useMutation, useMutationState, useQuery, useQueryClient } from "@tanstack/react-query";
import { useRouter } from "next/navigation";
import { liveAlerts, markAlertRead, markAllAlertsRead } from "@/features/alerts/api";
import { isMember, useSession } from "@/features/auth/session";
import { api } from "@/shared/lib/api/client";
import { endpoints } from "@/shared/lib/api/endpoints";
import { mockQuery } from "@/features/mock-query";
import { USE_MOCKS } from "@/shared/lib/api/config";
import { safeAppPath } from "@/shared/lib/safeUrl";
import {
  alertsData,
  type AlertGroup,
  type AlertItem,
  type AlertsData,
  type AlertType,
} from "@/features/alerts/mocks/alerts";

export const alertsKeys = {
  all: ["alerts"] as const,
  list: ["alerts", "list"] as const,
  unread: ["alerts", "unread"] as const,
};

/** 목업 모드: 예시 알림 중 안 읽은 것 */
const MOCK_UNREAD = alertsData.items.filter((a) => !a.read).length;

/**
 * 헤더 알림 점: 읽지 않은 알림 수. 가입을 마친 회원일 때만 물어요(로그아웃·약관 동의 전·실패면 0).
 * 다른 화면에서 알림이 와도 보이게 1분마다, 창으로 돌아올 때 다시 물어요
 */
export function useUnreadCount(): number {
  const session = useSession();
  const loggedIn = isMember(session.data);
  const q = useQuery({
    queryKey: alertsKeys.unread,
    queryFn: () => api.get<{ count: number }>(endpoints.notificationsUnreadCount),
    enabled: !USE_MOCKS && loggedIn,
    retry: false,
    staleTime: 30 * 1000,
    refetchInterval: 60 * 1000,
    refetchOnWindowFocus: true,
  });
  if (USE_MOCKS) return MOCK_UNREAD;
  return loggedIn ? (q.data?.count ?? 0) : 0;
}

/** 받기 전·로그인 전에 보여 줄 빈 값 */
const EMPTY: AlertsData = { items: [], settings: [], quietHours: "밤 10시 ~ 아침 8시" };

export function useAlertsData() {
  const session = useSession();
  const loggedIn = USE_MOCKS || isMember(session.data);
  const mock = useQuery({ ...mockQuery(alertsKeys.list, alertsData), enabled: USE_MOCKS });
  const live = useQuery({
    queryKey: [...alertsKeys.list, "live"],
    queryFn: liveAlerts,
    // 받은 알림은 가입을 마친 회원에게만 조회해요.
    enabled: !USE_MOCKS && loggedIn,
    retry: false,
  });
  return {
    data: USE_MOCKS ? mock.data : (loggedIn && live.data) || EMPTY,
    loggedIn,
    loading: !USE_MOCKS && (session.isPending || (loggedIn && live.isPending)),
    isError: !USE_MOCKS && live.isError,
  };
}

export type AlertTab = "전체" | AlertType;
export const alertTabs: AlertTab[] = ["전체", "공고", "혜택", "공지"];
const groups: AlertGroup[] = ["오늘", "어제", "이번 주", "이전"];

export type AlertView = AlertItem & { isRead: boolean; urgent: boolean };

/** 분류 탭 · 읽음 상태를 다뤄요 */
export function useAlerts() {
  const { data, loggedIn, loading, isError } = useAlertsData();
  const queryClient = useQueryClient();
  const router = useRouter();
  const [tab, setTab] = useState<AlertTab>("전체");
  // 누른 알림은 서버 응답을 기다리지 않고 바로 읽음으로 보여요
  const [mockRead, setMockRead] = useState<Record<string, boolean>>({});
  type Read = { ids: string[]; send: () => Promise<unknown> };
  const mutationKey = ["alerts", "mark-read"];
  const read = useMutation({
    mutationKey,
    mutationFn: (change: Read) => change.send(),
    onSettled: () => refreshAfterWrite(queryClient, alertsKeys.all),
  });
  const pending = useMutationState({
    filters: { mutationKey, status: "pending" },
    select: (mutation) => (mutation.state.variables as Read).ids,
  });
  const readNow = useMemo<Record<string, boolean>>(
    () => (USE_MOCKS ? mockRead : Object.fromEntries(pending.flat().map((id) => [id, true]))),
    [mockRead, pending],
  );
  const isRead = (a: AlertItem) => a.read || !!readNow[a.id];

  const unread = data.items.filter((a) => !isRead(a)).length;

  const grouped = useMemo(() => {
    const shown = tab === "전체" ? data.items : data.items.filter((a) => a.type === tab);
    return groups
      .map((g) => ({
        label: g,
        items: shown
          .filter((a) => a.group === g)
          .map<AlertView>((a) => ({
            ...a,
            isRead: a.read || !!readNow[a.id],
            urgent: a.icon === "clock",
          })),
      }))
      .filter((g) => g.items.length > 0);
  }, [data.items, tab, readNow]);

  const submit = (ids: string[], send: Read["send"]) => {
    if (USE_MOCKS) {
      setMockRead((prev) => ({ ...prev, ...Object.fromEntries(ids.map((id) => [id, true])) }));
      return;
    }

    read.mutate({ ids, send });
  };
  const markRead = (id: string) => submit([id], () => markAlertRead(id));

  return {
    data,
    tab,
    setTab,
    countOf: (t: AlertTab) =>
      t === "전체" ? data.items.length : data.items.filter((a) => a.type === t).length,
    grouped,
    loggedIn,
    unread,
    unreadText: loading
      ? "알림을 불러오고 있어요"
      : !loggedIn
        ? "로그인하면 알림을 볼 수 있어요"
        : isError
          ? "알림을 불러오지 못했어요"
          : unread
            ? `읽지 않은 알림 ${unread}개`
            : data.items.length
              ? "모두 읽었어요"
              : "아직 받은 알림이 없어요",
    markRead,
    /** 알림을 누르면 읽음으로 바꾸고 그 화면으로 가요 (앱 안 경로만, 「/\다른곳」도 막아요) */
    open: (a: AlertItem) => {
      const path = safeAppPath(a.linkPath);
      if (!path) {
        markRead(a.id);
        return;
      }
      // 눌러서 이동: 읽음과 「눌렀어요」를 함께 남겨요
      submit([a.id], () => markAlertClicked(a.id));
      router.push(path);
    },
    readAll: () => {
      submit(
        data.items.map((a) => a.id),
        markAllAlertsRead,
      );
    },
  };
}
