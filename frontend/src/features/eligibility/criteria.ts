import { useQuery } from "@tanstack/react-query";
import { api } from "@/shared/lib/api/client";
import { USE_MOCKS } from "@/shared/lib/api/config";
import { endpoints } from "@/shared/lib/api/endpoints";

/** GET /api/v1/eligibility/criteria. 금액은 원, 가구원 수("1"·"2" …)별 월액 */
export type Criteria = {
  year: number;
  validFrom: string;
  medianIncomeMonthlyWon: Record<string, number> | null;
  urbanWorkerIncomeMonthlyWon: Record<string, number> | null;
  /** 도시근로자 소득 값의 연도 (그해 값이 없으면 앞 해) */
  urbanWorkerIncomeYear: number | null;
  rankCriteria: unknown;
  /** 총자산 구간 경계 (작은 순) */
  assetCutsWon: number[];
  /** 자동차가액 구간 경계 (작은 순) */
  carCutsWon: number[];
};

/** 목업용 기준값 (실제 값은 API에서 받아요) */
export const mockCriteria: Criteria = {
  year: 2026,
  validFrom: "2026-01-01",
  medianIncomeMonthlyWon: {
    "1": 2564238,
    "2": 4199292,
    "3": 5359036,
    "4": 6494738,
    "5": 7556719,
    "6": 8555952,
    "7": 9515150,
  },
  urbanWorkerIncomeMonthlyWon: {
    "1": 3813363,
    "2": 5866270,
    "3": 8168429,
    "4": 8802202,
    "5": 9326985,
    "6": 9906263,
    "7": 10485541,
    "8": 11064819,
  },
  urbanWorkerIncomeYear: 2025,
  rankCriteria: null,
  assetCutsWon: [108_000_000, 245_000_000, 251_000_000, 345_000_000, 362_000_000],
  carCutsWon: [45_420_000],
};

export const criteriaKeys = { latest: ["eligibility", "criteria"] as const };

const DAY_MS = 24 * 60 * 60 * 1000;
const KST_OFFSET_MS = 9 * 60 * 60 * 1000;

// 적용일 자정 이후에는 전날 받은 표를 다시 쓰지 않아요
function untilMidnight(timestamp: number) {
  return DAY_MS - ((timestamp + KST_OFFSET_MS) % DAY_MS);
}

export function useCriteria() {
  return useQuery({
    queryKey: criteriaKeys.latest,
    queryFn: () =>
      USE_MOCKS
        ? Promise.resolve(mockCriteria)
        : api.get<Criteria>(endpoints.eligibilityCriteria, { cache: "no-store" }),
    staleTime: (query) => untilMidnight(query.state.dataUpdatedAt),
    refetchInterval: USE_MOCKS ? false : () => untilMidnight(Date.now()),
  });
}
