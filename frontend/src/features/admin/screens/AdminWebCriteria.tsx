"use client";

import { useState, type FormEvent } from "react";
import { AdminTitle, AdminTitleRow } from "@/features/admin/components/AdminShell";
import { scheduleMedianIncome } from "@/features/admin/api";
import { useAdminCriteria } from "@/features/admin/queries";
import { useQueryClient } from "@tanstack/react-query";
import { criteriaKeys } from "@/features/eligibility/criteria";
import { cn } from "@/shared/lib/cn";
import { USE_MOCKS } from "@/shared/lib/api/config";

type Tab = "income" | "score" | "region";

const TABS: { key: Tab; label: string }[] = [
  { key: "income", label: "기준중위소득" },
  { key: "score", label: "청약 가점표" },
  { key: "region", label: "지역 구분" },
];

const HOUSEHOLDS = [1, 2, 3, 4, 5, 6, 7];
const INCOME_STATE = { IN_EFFECT: "적용 중", SCHEDULED: "적용 예약", PAST: "지난 값" };

const won = (v: number) => new Intl.NumberFormat("ko-KR").format(Math.round(v));

const th = "border-line border-b border-solid px-[8px] py-[10px] font-bold";
const td = "border-line-soft border-b border-solid px-[8px] py-[12px] text-right";

function IncomePanel() {
  const { data, isPending, isError, refetch } = useAdminCriteria();
  const queryClient = useQueryClient();
  const [thisYear] = useState(() =>
    Number(
      new Intl.DateTimeFormat("en-US", { year: "numeric", timeZone: "Asia/Seoul" }).format(
        new Date(),
      ),
    ),
  );
  const [selected, setSelected] = useState<number | null>(null);
  const [editing, setEditing] = useState(false);
  const [saving, setSaving] = useState(false);
  const [note, setNote] = useState<string | null>(null);
  const year =
    selected ?? data.incomeYears.find((entry) => entry.state === "IN_EFFECT")?.year ?? thisYear;
  const years = [
    ...new Set([...data.incomeYears.map((entry) => entry.year), thisYear, thisYear + 1]),
  ].sort((a, b) => a - b);
  const entry = data.incomeYears.find((item) => item.year === year);
  const values = entry?.data.monthlyWon;
  const schedule = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();

    if (USE_MOCKS || saving) {
      return;
    }

    const form = new FormData(event.currentTarget);
    const monthly: Record<string, number> = {};
    const source = String(form.get("source") ?? "").trim();

    for (const size of HOUSEHOLDS) {
      const text = String(form.get(String(size)) ?? "").trim();
      const amount = Number(text.replaceAll(",", ""));

      if (
        !/^(?:\d+|\d{1,3}(?:,\d{3})+)$/.test(text) ||
        !Number.isSafeInteger(amount) ||
        amount <= (monthly[size - 1] ?? 0)
      ) {
        setNote(
          `${size}인 가구 금액을 확인해 주세요. 1~7인 가구의 월액을 증가하는 순서로 입력해 주세요.`,
        );

        return;
      }

      monthly[size] = amount;
    }

    if (!source) {
      setNote("고시 번호나 출처를 입력해 주세요.");

      return;
    }

    setSaving(true);

    try {
      await scheduleMedianIncome(year, monthly, source);
      const refreshed = await refetch();
      const saved = refreshed.data?.incomeYears.find((item) => item.year === year);

      if (
        refreshed.isError ||
        !saved ||
        HOUSEHOLDS.some((size) => saved.data.monthlyWon[size] !== monthly[size])
      ) {
        setNote("저장 요청 후 값 확인에 실패했어요. 새로고침해 등록 상태를 확인해 주세요.");

        return;
      }

      setEditing(false);
      setNote(`${year}년 기준 중위소득을 저장했어요.`);
      void queryClient.invalidateQueries({ queryKey: criteriaKeys.latest });
    } catch (e) {
      setNote(e instanceof Error ? e.message : String(e));
    } finally {
      setSaving(false);
    }
  };

  if (isPending) {
    return <p role="status">기준 중위소득을 불러오고 있어요.</p>;
  }

  if (isError) {
    return (
      <button type="button" onClick={() => void refetch()}>
        기준 중위소득 다시 불러오기
      </button>
    );
  }

  return (
    <div className="flex flex-wrap items-start gap-[20px]">
      <section
        aria-labelledby="inc-h"
        className="rounded-card-lg bg-surface box-content flex min-w-0 flex-col gap-[16px] px-[28px] py-[26px]"
        style={{ flex: "999 1 560px" }}
      >
        <div className="flex flex-wrap items-center justify-between gap-[12px]">
          <div className="flex flex-col gap-[4px]">
            <h2 id="inc-h" className="tracking-title m-0 text-[21px] font-extrabold">
              기준중위소득 (월)
            </h2>
            <span className="text-text-sub text-[14px]">
              <a
                href="https://www.mohw.go.kr/menu.es?mid=a10708010900"
                target="_blank"
                rel="noreferrer"
              >
                보건복지부 고시
              </a>{" "}
              · 매년 1월 1일 바뀌어요
            </span>
          </div>
          <div role="group" aria-label="연도" className="bg-fill flex flex-wrap rounded-sm p-[4px]">
            {years.map((y) => {
              const on = y === year;
              const record = data.incomeYears.find((item) => item.year === y);

              return (
                <button
                  key={y}
                  type="button"
                  aria-pressed={on}
                  disabled={saving}
                  onClick={() => {
                    setSelected(y);
                    setEditing(false);
                    setNote(null);
                  }}
                  className={cn(
                    "min-h-[38px] cursor-pointer rounded-[9px] border-0 px-[14px] text-[14px] font-bold",
                    on ? "bg-surface text-text shadow-seg" : "text-text-sub bg-transparent",
                  )}
                >
                  {y} · {record ? INCOME_STATE[record.state] : "미등록"}
                </button>
              );
            })}
          </div>
        </div>

        {note && (
          <p role="status" className="text-check-text text-[15px]">
            {note}
          </p>
        )}
        {values && !editing ? (
          <>
            <div className="overflow-x-auto">
              <table className="w-full min-w-[560px] border-collapse text-[15px]">
                <thead>
                  <tr className="text-text-sub text-[13px]">
                    <th scope="col" className={cn(th, "text-left")}>
                      가구원 수
                    </th>
                    {["100%", "60%", "120%", "150%"].map((h) => (
                      <th key={h} scope="col" className={cn(th, "text-right")}>
                        {h}
                      </th>
                    ))}
                  </tr>
                </thead>
                <tbody>
                  {Object.entries(values).map(([size, v]) => (
                    <tr key={size}>
                      <th
                        scope="row"
                        className="border-line-soft border-b border-solid px-[8px] py-[12px] text-left font-bold"
                      >
                        {size}인
                      </th>
                      <td className={cn(td, "font-extrabold")}>{won(v)}</td>
                      <td className={cn(td, "text-text-sub")}>{won(v * 0.6)}</td>
                      <td className={cn(td, "text-text-sub")}>{won(v * 1.2)}</td>
                      <td className={cn(td, "text-text-sub")}>{won(v * 1.5)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            <span className="text-text-sub text-[13px]">
              단위 원 · 비율 칸은 100% 값으로 자동 계산 · 8인 이상은 고시 산식으로 계산
            </span>
            {entry?.state === "SCHEDULED" && entry.validFrom === `${year}-01-01` && !USE_MOCKS && (
              <button
                type="button"
                onClick={() => {
                  setEditing(true);
                  setNote(null);
                }}
                className="rounded-control bg-fill min-h-[44px] cursor-pointer"
              >
                예약 금액 수정
              </button>
            )}
          </>
        ) : (
          <form key={year} onSubmit={schedule} className="flex flex-col gap-[16px]">
            <div className="rounded-tile bg-check-bg text-check-text px-[16px] py-[14px] text-[15px] font-bold">
              {year > thisYear
                ? `${year}년 1월 1일부터 적용돼요`
                : "저장하면 다음 판정부터 적용돼요"}
            </div>
            <div
              className="grid gap-[12px]"
              style={{ gridTemplateColumns: "repeat(auto-fit, minmax(200px, 1fr))" }}
            >
              {HOUSEHOLDS.map((size) => (
                <label key={size} className="flex flex-col gap-[6px] text-[14px] font-bold">
                  {size}인 가구 (100%)
                  <span className="relative flex">
                    <input
                      type="text"
                      inputMode="numeric"
                      name={String(size)}
                      required
                      disabled={saving}
                      defaultValue={values?.[size]}
                      placeholder="고시값 입력"
                      className="border-line text-text min-h-[50px] min-w-0 flex-1 rounded-sm border border-solid pr-[40px] pl-[14px] text-[16px]"
                    />
                    <span className="text-text-sub absolute top-1/2 right-[14px] -translate-y-1/2 text-[15px]">
                      원
                    </span>
                  </span>
                </label>
              ))}
            </div>
            <label className="flex flex-col gap-[6px] text-[14px] font-bold">
              고시 번호 또는 출처
              <input
                name="source"
                required
                maxLength={300}
                disabled={saving}
                defaultValue={entry?.source ?? ""}
                className="border-line min-h-[44px] rounded-sm border border-solid px-[14px]"
              />
            </label>
            <div className="flex flex-wrap gap-[8px]">
              <button
                type="submit"
                disabled={saving || USE_MOCKS}
                className="rounded-control bg-brand min-h-[50px] cursor-pointer border-0 px-[20px] text-[15px] font-extrabold text-white"
              >
                {saving ? "저장 중" : year > thisYear ? "적용 예약" : "저장"}
              </button>
              {editing && (
                <button
                  type="button"
                  disabled={saving}
                  onClick={() => {
                    setEditing(false);
                    setNote(null);
                  }}
                  className="rounded-control bg-fill text-text min-h-[50px] cursor-pointer border-0 px-[18px] text-[15px] font-bold"
                >
                  취소
                </button>
              )}
            </div>
          </form>
        )}
      </section>

      <div className="flex min-w-0 flex-col gap-[16px]" style={{ flex: "1 1 300px" }}>
        <section
          aria-labelledby="use-h"
          className="rounded-card-lg bg-surface flex flex-col gap-[10px] p-[24px]"
        >
          <h2 id="use-h" className="m-0 text-[18px] font-extrabold">
            이 값을 쓰는 판정 틀 {data.rulesCount}개
          </h2>
          {data.rules.map((r) => (
            <span
              key={r.name}
              className="border-line-soft flex justify-between border-b border-solid py-[8px] text-[14px]"
            >
              <span>{r.name}</span>
              <span className="text-text-sub">{r.ratio}</span>
            </span>
          ))}
          {/* 실제 API는 목록을 다 주므로 「더 보기」 없음 */}
          {USE_MOCKS && (
            <a
              href="#"
              className="inline-flex min-h-[44px] items-center text-[14px] font-bold no-underline"
            >
              {data.rulesCount - data.rules.length}개 더 보기
            </a>
          )}
        </section>
        <section
          aria-labelledby="his-h"
          className="rounded-card-lg bg-surface flex flex-col gap-[8px] p-[24px]"
        >
          <h2 id="his-h" className="m-0 mb-[4px] text-[18px] font-extrabold">
            바꾼 기록
          </h2>
          {data.history.map((h, i) => (
            <span
              key={`${i}-${h.title}`}
              className={cn(
                "flex flex-col gap-[2px] py-[8px] text-[14px] wrap-anywhere",
                i < data.history.length - 1 && "border-line-soft border-b border-solid",
              )}
            >
              <span className="font-bold">{h.title}</span>
              <span className="text-text-sub">{h.meta}</span>
            </span>
          ))}
        </section>
      </div>
    </div>
  );
}

function ScorePanel() {
  const { data } = useAdminCriteria();
  return (
    <section
      aria-labelledby="sc-h"
      className="rounded-card-lg bg-surface flex flex-col gap-[18px] px-[28px] py-[26px]"
    >
      <div className="flex flex-col gap-[4px]">
        <h2 id="sc-h" className="tracking-title m-0 text-[21px] font-extrabold">
          청약 가점표 · 만점 {data.score.max}점
        </h2>
        <span className="text-text-sub text-[14px]">
          <a href="https://www.law.go.kr/법령/주택공급에관한규칙" target="_blank" rel="noreferrer">
            주택공급에 관한 규칙 별표 1
          </a>{" "}
          · 청약 가점은 이 기준으로 계산해요
        </span>
      </div>
      <div
        className="grid gap-[14px]"
        style={{ gridTemplateColumns: "repeat(auto-fit, minmax(240px, 1fr))" }}
      >
        {data.score.items.map((it) => (
          <div key={it.name} className="bg-bg flex flex-col gap-[8px] rounded-[20px] p-[20px]">
            <span className="text-[15px] font-extrabold">{it.name}</span>
            <span className="text-brand-strong text-[30px] font-extrabold">{it.max}점</span>
            <span className="text-text-sub text-[14px] leading-[1.6]">{it.rule}</span>
          </div>
        ))}
      </div>
      <span className="text-text-sub text-[14px]">
        기준 {data.score.lastChecked} · 여기서는 볼 수만 있어요. 법령이 바뀌면 개발팀이 반영해요
      </span>
    </section>
  );
}

function RegionPanel() {
  const { data } = useAdminCriteria();
  return (
    <section
      aria-labelledby="rg-h"
      className="rounded-card-lg bg-surface flex flex-col gap-[6px] px-[28px] py-[26px]"
    >
      <div className="mb-[10px] flex flex-col gap-[4px]">
        <h2 id="rg-h" className="tracking-title m-0 text-[21px] font-extrabold">
          수도권 과밀억제권역
        </h2>
        <span className="text-text-sub text-[14px]">
          <a
            href="https://www.law.go.kr/법령/수도권정비계획법시행령"
            target="_blank"
            rel="noreferrer"
          >
            수도권정비계획법 시행령 별표 1
          </a>{" "}
          기준이에요. 공고별 규제지역 지정과는 별개예요.
        </span>
      </div>
      {data.regions.map((r, i) => (
        <div
          key={r.name}
          className={cn(
            "grid gap-[12px] py-[14px] text-[15px]",
            i < data.regions.length - 1 && "border-line-soft border-b border-solid",
          )}
          style={{ gridTemplateColumns: "140px minmax(0, 1fr)" }}
        >
          <span className="font-bold">{r.name}</span>
          <span>{r.scope}</span>
        </div>
      ))}
      <span className="text-text-sub pt-[8px] text-[13px]">
        참고용 목록이에요 · 판정에는 쓰지 않고, 여기서 바꿀 수 없어요
      </span>
    </section>
  );
}

export function AdminWebCriteria() {
  const [tab, setTab] = useState<Tab>("income");

  return (
    <>
      <AdminTitleRow>
        <AdminTitle
          title="기준값"
          desc="기준 중위소득은 적용일부터 새로 요청하는 판정에 반영돼요"
        />
        <div
          role="tablist"
          aria-label="기준값 종류"
          className="rounded-control bg-surface flex p-[4px]"
        >
          {TABS.map((t) => {
            const on = t.key === tab;
            return (
              <button
                key={t.key}
                type="button"
                role="tab"
                aria-selected={on}
                onClick={() => setTab(t.key)}
                className={cn(
                  "min-h-[42px] cursor-pointer rounded-[10px] border-0 px-[16px] text-[15px] font-bold",
                  on ? "bg-text text-white" : "text-text-sub bg-transparent",
                )}
              >
                {t.label}
              </button>
            );
          })}
        </div>
      </AdminTitleRow>

      {tab === "income" && <IncomePanel />}
      {tab === "score" && <ScorePanel />}
      {tab === "region" && <RegionPanel />}
    </>
  );
}
