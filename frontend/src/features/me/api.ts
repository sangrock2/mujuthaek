"use client";

// 내 정보 화면의 실제 API: 알림 설정 · 관심 조건 · 제보 · 회원 탈퇴
import { storeAfterWrite } from "@/shared/lib/queryWrites";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { markWithdrawalStarted } from "@/features/auth/deviceData";
import { isMember, useSession } from "@/features/auth/session";
import { API_BASE_URL, api, ApiError, isTermsNotAgreed } from "@/shared/lib/api/client";
import { USE_MOCKS } from "@/shared/lib/api/config";
import { endpoints } from "@/shared/lib/api/endpoints";
import { safeAppPath } from "@/shared/lib/safeUrl";

/* ── 알림 설정 (GET·PUT /api/users/me/notification-settings) ───────────── */

/** 백엔드 NotificationSettings. 꺼도 알림함에는 남고 푸시만 안 가요 */
export type NotificationSettings = {
  newNotice: boolean;
  newSupport: boolean;
  deadline: boolean;
  correction: boolean;
  followUp: boolean;
  quietEnabled: boolean;
};

const DEFAULT_SETTINGS: NotificationSettings = {
  newNotice: true,
  newSupport: true,
  deadline: true,
  correction: true,
  followUp: true,
  quietEnabled: false,
};

export function useNotificationSettings() {
  const session = useSession();
  const settingsKey = ["me", "notification-settings", session.data?.id] as const;
  const client = useQueryClient();
  const loggedIn = isMember(session.data);
  const q = useQuery({
    queryKey: settingsKey,
    queryFn: () => api.get<NotificationSettings>(endpoints.notificationSettings),
    enabled: !USE_MOCKS && loggedIn,
    retry: false,
  });
  const save = useMutation({
    mutationFn: (patch: Partial<NotificationSettings>) => {
      const current = client.getQueryData<NotificationSettings>(settingsKey);

      if (!current && !USE_MOCKS) {
        throw new Error("알림 설정을 다시 불러와 주세요.");
      }

      const next = { ...(current ?? DEFAULT_SETTINGS), ...patch };

      return USE_MOCKS
        ? Promise.resolve(next)
        : api.put<NotificationSettings>(endpoints.notificationSettings, next);
    },
    scope: { id: "notification-settings" },
    onMutate: () => client.cancelQueries({ queryKey: settingsKey }),
    onSuccess: (saved) => storeAfterWrite(client, settingsKey, saved),
    onError: () => client.invalidateQueries({ queryKey: settingsKey }),
  });
  // 저장 중인 값만 화면에 겹쳐 보여 실패해도 이전 응답 전체를 복원하지 않아요.
  const value = { ...(q.data ?? DEFAULT_SETTINGS), ...(save.isPending ? save.variables : {}) };
  return {
    value,
    loading: !USE_MOCKS && loggedIn && q.isPending,
    loggedIn: USE_MOCKS || loggedIn,
    failed: save.isError,
    readError: q.isError,
    refresh: q.refetch,
    saving: save.isPending,
    set: (patch: Partial<NotificationSettings>) => save.mutate(patch),
    /** 저장이 끝날 때까지 기다려요 (실패하면 throw, 화면 값은 되돌아가요) */
    setAsync: (patch: Partial<NotificationSettings>) => save.mutateAsync(patch),
  };
}

/* ── 관심 조건 (GET·PUT·DELETE /api/users/me/interests/{kind}) ─────────── */

export type InterestKind = "housing" | "business" | "support";

/** 백엔드 관심 조건. 목록이 비면 「모두」, saved=false면 아직 저장 안 함(새 공고 알림이 안 가요) */
export type Interest = {
  saved: boolean;
  regionCodes: string[];
  includeNationwide: boolean;
  noticeTypes?: string[];
  industryCodes?: string[];
  startupStages?: string[];
  supportKinds?: string[];
};

/** 화면의 지역 코드(시·도 2자리 · 시군구 5자리) → 백엔드 코드(시·도 전체는 xx000) */
export const toInterestRegion = (code: string) => (code.length === 2 ? `${code}000` : code);
/** 백엔드 코드 → 화면의 지역 코드 */
export const fromInterestRegion = (code: string) =>
  code.endsWith("000") ? code.slice(0, 2) : code;

export const interestKey = (kind: InterestKind) => ["me", "interests", kind] as const;

const EMPTY_INTEREST: Interest = { saved: false, regionCodes: [], includeNationwide: true };

export function useInterest(kind: InterestKind) {
  const session = useSession();
  const client = useQueryClient();
  const loggedIn = isMember(session.data);
  const key = [...interestKey(kind), session.data?.id] as const;
  const q = useQuery({
    queryKey: key,
    queryFn: () => api.get<Interest>(endpoints.interests(kind)),
    enabled: !USE_MOCKS && loggedIn,
    retry: false,
  });
  const save = useMutation({
    mutationFn: (body: Omit<Interest, "saved">) =>
      USE_MOCKS
        ? Promise.resolve({ ...body, saved: true })
        : api.put<Interest>(endpoints.interests(kind), body),
    scope: { id: "interest-" + kind },
    onSuccess: (saved) => storeAfterWrite(client, key, saved),
  });
  const remove = useMutation({
    mutationFn: () => (USE_MOCKS ? Promise.resolve(null) : api.delete(endpoints.interests(kind))),
    scope: { id: "interest-" + kind },
    onSuccess: () => storeAfterWrite(client, key, EMPTY_INTEREST),
  });
  return {
    value: q.data ?? client.getQueryData<Interest>(key) ?? EMPTY_INTEREST,
    loading: !USE_MOCKS && loggedIn && q.isPending,
    save: save.mutateAsync,
    saving: save.isPending,
    error: q.isError,
    refresh: q.refetch,
    saveFailed: save.isError,
    remove: remove.mutateAsync,
  };
}

/* ── 제보 ─────────────────────────────────────────────────────────── */

/** 일반 제보 종류 (백엔드 field) */
export type GeneralReportKind = "MISSING_NOTICE" | "WRONG_INFO" | "APP_ERROR" | "ETC";

export const generalReportKinds: { key: GeneralReportKind; label: string }[] = [
  { key: "MISSING_NOTICE", label: "빠진 공고·정책" },
  { key: "WRONG_INFO", label: "틀린 정보" },
  { key: "APP_ERROR", label: "화면 오류" },
  { key: "ETC", label: "기타" },
];

/** 대상이 있는 제보: 공고 · 혜택 · 창업지원 사업(사업공간 모집 포함) */
export type ReportTarget = { kind: "notice" | "benefit" | "program"; id: string };

export type ReportBody = {
  field: string;
  currentValue?: string;
  reportedValue?: string;
  note?: string;
  screen?: string;
};

/** 백엔드 제보 오류 → 안내 문구 */
export function reportErrorMessage(error: unknown) {
  if (isTermsNotAgreed(error)) return "약관에 동의하면 제보할 수 있어요. 동의 화면으로 이동해요";
  if (error instanceof ApiError) {
    if (error.status === 401) return "로그인하면 제보할 수 있어요";
    if (error.status === 409) return "같은 칸에 보낸 제보를 아직 확인하고 있어요";
    if (error.status === 429) return "제보는 하루에 20건까지 보낼 수 있어요";
    if (error.status === 400) return "내용을 확인해 주세요 (맞는 값이나 설명 중 하나는 필요해요)";
    if (error.status === 404) return "제보할 공고를 찾지 못했어요";
  }
  return "보내지 못했어요. 잠시 뒤 다시 해 주세요";
}

export const myReportsKey = ["me", "reports"] as const;

export async function sendReport(target: ReportTarget | null, body: ReportBody) {
  if (USE_MOCKS) return;
  const path = !target
    ? endpoints.generalReports
    : target.kind === "notice"
      ? endpoints.noticeReports(target.id)
      : target.kind === "benefit"
        ? endpoints.benefitReports(target.id)
        : endpoints.programReports(target.id);
  await api.post(path, body);
}

/** 내 제보 한 줄 (백엔드 MyReportResponse) */
export type MyReport = {
  id: string;
  kind: "NOTICE" | "BENEFIT" | "PROGRAM" | "AREA" | "GENERAL";
  targetId: string | null;
  targetTitle: string | null;
  field: string;
  reportedValue: string | null;
  note: string | null;
  status: "NEW" | "DOING" | "DONE";
  result: "FIXED" | "KEPT" | null;
  reply: string | null;
  createdAt: string;
  handledAt: string | null;
  linkPath: string | null;
};

export function useMyReports() {
  const session = useSession();
  const loggedIn = isMember(session.data);
  const q = useQuery({
    queryKey: myReportsKey,
    queryFn: () => api.get<{ items: MyReport[] }>(endpoints.myReports).then((r) => r.items),
    enabled: !USE_MOCKS && loggedIn,
    retry: false,
  });
  return {
    items: q.data ?? [],
    loading: !USE_MOCKS && loggedIn && q.isPending,
    /** 불러오지 못했어요(서버 오류·아직 배포 안 됨 등). 예전에는 「보낸 제보가 없어요」로 보여 헷갈렸어요 */
    failed: !USE_MOCKS && loggedIn && q.isError,
    retry: () => void q.refetch(),
    loggedIn,
  };
}

/* ── 회원 탈퇴 ────────────────────────────────────────────────────── */

export type WithdrawalStart = {
  provider: string;
  reauthUrl: string;
  expiresIn: number;
  otherProviders: string[];
};

/**
 * 탈퇴 시작: 본인 확인용 다시 로그인 주소를 받아요. 함께 연결된 다른 소셜(otherProviders)은 서버가 끊을 수 없어서 미리 알려 줘요.
 * 이동은 {@link goWithdrawal}로
 */
export function startWithdrawal(provider?: string) {
  return api.post<WithdrawalStart>(
    `${endpoints.withdrawal}${provider ? `?provider=${encodeURIComponent(provider.toLowerCase())}` : ""}`,
  );
}

/**
 * 다시 로그인 주소로 이동 → 회원 삭제 → /withdrawn. 백엔드가 준 주소는 서버 주소일 수 있어서(Vercel 뒤)
 * 경로만 써서 API 주소(운영은 이 사이트, 로컬은 NEXT_PUBLIC_API_BASE_URL)로 가요.
 * 경로가 「//다른곳」처럼 다른 사이트로 가는 모양이면 이동하지 않고 false예요 (2026-11-16 보안 감사 L-4)
 */
export function goWithdrawal(start: WithdrawalStart): boolean {
  let path: string | null = null;
  try {
    const url = new URL(start.reauthUrl, window.location.origin);
    path = safeAppPath(`${url.pathname}${url.search}`);
  } catch {
    path = null;
  }
  if (!path) return false;
  // 탈퇴 완료 화면이 이 탭에서 시작한 탈퇴인지 알고 기기 데이터를 지우게 표시해요
  markWithdrawalStarted();
  // 백엔드 OAuth 주소(rewrites로 넘김)라 Next 화면 이동이 아니라 페이지를 새로 열어요
  // eslint-disable-next-line @next/next/no-location-assign-relative-destination -- Next 화면이 아니라 백엔드로 가는 주소예요
  window.location.href = `${API_BASE_URL}${path}`;
  return true;
}
