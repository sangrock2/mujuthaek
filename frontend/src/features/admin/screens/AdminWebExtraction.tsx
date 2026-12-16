"use client";

import Link from "next/link";
import { useState } from "react";
import { AdminTitle, AdminTitleRow } from "@/features/admin/components/AdminShell";
import {
  type ExtractionStats,
  type StatusGroup,
  useExtractionStats,
} from "@/features/admin/extraction-stats";
import { cn } from "@/shared/lib/cn";

const PERIODS = [7, 30, 90];

const num = (n: number) => n.toLocaleString("ko-KR");
// 관리자 「추출 과정」 화면과 같은 달러 표기
const usd = (n: number | null) =>
  n === null ? "–" : `$${n !== 0 && n < 0.01 ? n.toFixed(6) : n.toFixed(3)}`;
const pct = (r: number | null) => (r === null ? "–" : `${Math.round(r * 1000) / 10}%`);
const shortDay = (iso: string) => `${Number(iso.slice(5, 7))}/${Number(iso.slice(8, 10))}`;
const when = (iso: string) =>
  new Date(iso).toLocaleString("ko-KR", {
    month: "numeric",
    day: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  });

/** 상태 묶음 색: 상태를 나타내는 색이라 이름표와 함께만 써요 */
const GROUP_STYLE: Record<StatusGroup, { bar: string; tag: string }> = {
  AUTO: { bar: "bg-brand", tag: "bg-ok-bg text-ok-text" },
  PARTIAL: { bar: "bg-brand-deep-text-2", tag: "bg-brand-soft text-brand-strong" },
  REVIEW: { bar: "bg-warn-dot", tag: "bg-check-bg text-check-text" },
  FAILED: { bar: "bg-danger-text", tag: "bg-danger-bg text-danger-text" },
  APPROVED: { bar: "bg-primary", tag: "bg-fill text-text" },
  WAITING_SOURCE: { bar: "bg-warn-dot", tag: "bg-check-bg text-check-text" },
  INTERRUPTED: { bar: "bg-text-sub", tag: "bg-fill text-text-sub" },
  REJECTED: { bar: "bg-danger-text", tag: "bg-danger-bg text-danger-text" },
  SUPERSEDED: { bar: "bg-text-sub", tag: "bg-fill text-text-sub" },
  OTHER: { bar: "bg-off", tag: "bg-fill text-text-sub" },
};

/** 관리자 「추출 비용·품질」: 기간별 처리 공고·자동·부분 통과 비율·공고당 비용·담당별 비용 비중·멈춤·하루 추이 */
export function AdminWebExtraction() {
  const [days, setDays] = useState(30);
  const { data, isPending, isError, isFetching, refetch } = useExtractionStats(days);

  return (
    <>
      <AdminTitleRow>
        <AdminTitle
          title="추출 비용·품질"
          desc="공고 추출에 든 비용과, 자동·부분 통과 비율·담당 에이전트가 멈춘 횟수를 기간별로 봐요"
        />
        <div role="group" aria-label="기간" className="flex flex-wrap gap-[6px]">
          {PERIODS.map((p) => (
            <button
              key={p}
              type="button"
              aria-pressed={days === p}
              onClick={() => setDays(p)}
              className={cn(
                "rounded-pill min-h-[40px] cursor-pointer border-0 px-[16px] text-[14px] font-bold",
                days === p ? "bg-text text-white" : "bg-surface text-text-sub",
              )}
            >
              최근 {p}일
            </button>
          ))}
        </div>
      </AdminTitleRow>

      {isPending && <Empty text="불러오는 중이에요" />}
      {(isError || data?.usage.state === "error" || (data && !data.costBasis)) && (
        <div role="alert" className="flex items-center gap-3 text-sm">
          {isError
            ? data
              ? "새로고침에 실패해 이전 결과를 표시합니다."
              : "추출 집계를 불러오지 못했습니다."
            : !data?.costBasis
              ? "사용량별 집계가 아직 준비되지 않았습니다."
              : "상세 호출 기록을 불러오지 못했습니다."}
          <button
            type="button"
            className="cursor-pointer font-bold underline"
            disabled={isFetching}
            onClick={() => void refetch()}
          >
            다시 불러오기
          </button>
        </div>
      )}
      {data?.costBasis === "USAGE_BY_ATTEMPT" && (
        <div className="flex flex-col gap-[20px]">
          <Dashboard data={data} />
        </div>
      )}
    </>
  );
}

function Dashboard({ data }: { data: ExtractionStats }) {
  const { statuses, usage } = data;
  const groups = statuses.groups;
  const auto = groups.find((g) => g.group === "AUTO");
  const partial = groups.find((g) => g.group === "PARTIAL");
  const ready = usage.state === undefined || usage.state === "ready";
  const breakdown = data.costBreakdown;
  const resolverRate = usage.resolver.agents
    ? usage.resolver.adopted / usage.resolver.agents
    : null;

  return (
    <>
      <span className="text-text-sub text-[13px]">
        {data.since} ~ {data.until} (한국 시간) · 처리 작업 {num(data.jobs)}건
      </span>

      <section
        aria-label="요약"
        className="grid gap-[14px]"
        style={{ gridTemplateColumns: "repeat(auto-fit, minmax(200px, 1fr))" }}
      >
        <Stat
          label="추출 시도한 원본·버전"
          value={`${num(data.notices)}건`}
          note="실패·검수 대기 포함 · 공개 공고 수와 달라요"
        />
        <Stat
          label="자동·부분 통과"
          value={pct(statuses.publishedWithoutReviewRatio)}
          note={`자동 ${num(auto?.notices ?? 0)} · 부분 ${num(partial?.notices ?? 0)}건`}
        />
        <Stat
          label="사용량 기준 비용"
          value={usd(data.costUsd)}
          note={`공고당 평균 ${usd(data.costPerNotice.avgUsd)} · 최대 ${usd(data.costPerNotice.maxUsd)}`}
        />
        {breakdown && (
          <Stat
            label="실패한 시도 비용"
            value={usd(breakdown.failed.usageEstimateUsd)}
            note={`실패 ${num(breakdown.failed.jobs)}회 · 전체 비용의 ${pct(data.costUsd ? breakdown.failed.usageEstimateUsd / data.costUsd : null)}`}
          />
        )}
      </section>

      <Card
        title="공고별 최종 상태"
        desc="같은 원본·버전은 마지막 추출 상태로 한 번만 셉니다. 검수 대기에는 대기열에서 숨겨진 마감 공고도 포함됩니다."
      >
        {data.notices === 0 ? (
          <span className="text-text-sub text-[14px]">이 기간에 처리한 공고가 없어요</span>
        ) : (
          <>
            <div
              className="flex h-[18px] gap-[2px] overflow-hidden rounded-[4px]"
              role="img"
              aria-label={groups.map((g) => `${g.label} ${g.notices}건`).join(", ")}
            >
              {groups
                .filter((g) => g.notices > 0)
                .map((g) => (
                  <div
                    key={g.group}
                    className={cn("h-full", GROUP_STYLE[g.group].bar)}
                    style={{ flexGrow: g.notices, flexBasis: 0 }}
                    title={`${g.label} ${num(g.notices)}건 (${pct(g.ratio)})`}
                  />
                ))}
            </div>
            <ul className="m-0 flex list-none flex-wrap gap-x-[20px] gap-y-[8px] p-0 text-[14px]">
              {groups
                .filter((g) => g.notices > 0)
                .map((g) => (
                  <li key={g.group} className="flex items-center gap-[8px]">
                    <span
                      aria-hidden
                      className={cn("h-[10px] w-[10px] rounded-[3px]", GROUP_STYLE[g.group].bar)}
                    />
                    <span className="font-semibold">{g.label}</span>
                    <span className="text-text-sub">
                      {num(g.notices)}건 ({pct(g.ratio)})
                    </span>
                  </li>
                ))}
            </ul>
            <span className="text-text-sub text-[13px]">
              상태별{" "}
              {Object.entries(statuses.byStatus)
                .map(([s, n]) => `${s} ${num(n)}`)
                .join(" · ")}
            </span>
          </>
        )}
      </Card>

      {breakdown && (
        <Card
          title="시도별 비용"
          desc="재시도에 성공해도 앞선 실패 비용은 실패한 시도에 남습니다. 원문 대기와 중단은 따로 셉니다."
        >
          <div className="overflow-x-auto">
            <table className="w-full text-right text-[14px] whitespace-nowrap tabular-nums">
              <thead className="text-text-sub">
                <tr>
                  <th className="text-left">처리 결과</th>
                  <th>시도</th>
                  <th>사용량 기준 비용</th>
                  <th>비용 비중</th>
                </tr>
              </thead>
              <tbody>
                {groups
                  .filter((g) => g.jobs)
                  .map((g) => (
                    <tr key={g.group}>
                      <th className="py-1 text-left">{g.label}</th>
                      <td>{num(g.jobs ?? 0)}회</td>
                      <td>{usd(g.costUsd)}</td>
                      <td>{pct(data.costUsd ? g.costUsd / data.costUsd : null)}</td>
                    </tr>
                  ))}
              </tbody>
            </table>
          </div>
          <p className="text-text-sub m-0 text-[13px]">
            응답 사용량과 모델 단가로 계산한 추정치입니다. 과거에는 예약액과 정산액이 다른 호출만
            사용량으로 추정했습니다.
          </p>
          <div className="bg-off rounded-[12px] p-4 text-[13px]">
            <strong>비용 산출 근거</strong>
            <div className="mt-2 overflow-x-auto">
              <table className="w-full text-right whitespace-nowrap tabular-nums">
                <thead>
                  <tr>
                    <th className="text-left">범위</th>
                    <th>사용량 확인</th>
                    <th>과거 추정</th>
                    <th>제외한 예약 상한</th>
                    <th>장부 미연결</th>
                  </tr>
                </thead>
                <tbody>
                  {(["all", "failed"] as const).map((k) => (
                    <tr key={k}>
                      <th className="py-1 text-left">{k === "all" ? "전체" : "실패"}</th>
                      <td>{usd(breakdown[k].confirmedUsd)}</td>
                      <td>{usd(breakdown[k].inferredUsd)}</td>
                      <td>{usd(breakdown[k].reservationMatchUsd)}</td>
                      <td>{usd(breakdown[k].unclassifiedUsd)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            <p className="mt-2 mb-0">
              예약 상한과 장부 미연결 금액은 청구 여부가 불확실해 합계에서 제외합니다.
              {breakdown.failed.creditLimitMatchUsd > 0 &&
                ` 실패 시 제외한 상한 중 ${usd(breakdown.failed.creditLimitMatchUsd)}는 크레딧 한도 오류 작업에 해당합니다.`}
            </p>
          </div>
        </Card>
      )}
      <Grid>
        <Card title="하루 비용" desc="그날 처리한 작업의 비용(달러) 합이에요">
          <DailyBars
            data={data.daily}
            value={(d) => d.costUsd}
            label={(d) => `${d.date} ${usd(d.costUsd)} · 작업 ${num(d.jobs)}건`}
          />
        </Card>
        <Card title="하루 처리 공고" desc="그날 작업이 있었던 공고 수예요">
          <DailyBars
            data={data.daily}
            value={(d) => d.notices}
            label={(d) => `${d.date} 공고 ${num(d.notices)}건 · 작업 ${num(d.jobs)}건`}
          />
        </Card>
      </Grid>

      {usage.state === "pending" && (
        <span role="status" className="text-text-sub text-sm">
          담당별 호출과 캐시 기록을 집계하고 있습니다.
        </span>
      )}
      {ready && (
        <Grid>
          <Card
            title="담당별 비용 비중"
            desc="작업 기록의 호출 비용을 담당 에이전트별로 더했어요(받은 응답의 사용량으로 계산)"
          >
            {usage.byAgent.length === 0 ? (
              <span className="text-text-sub text-[14px]">작업 기록이 없어요</span>
            ) : (
              <ul className="m-0 flex list-none flex-col gap-[10px] p-0">
                {usage.byAgent.map((a) => (
                  <li key={a.agent} className="flex flex-col gap-[4px]">
                    <div className="flex items-baseline justify-between gap-[12px] text-[14px]">
                      <span className="min-w-0 truncate font-semibold" title={a.label}>
                        {a.label}
                      </span>
                      <span className="text-text-sub flex-none">
                        {pct(a.share)} · {usd(a.costUsd)} · 호출 {num(a.calls)}
                      </span>
                    </div>
                    <Bar share={(a.share ?? 0) * 100} />
                  </li>
                ))}
              </ul>
            )}
          </Card>

          <Card
            title="멈춤·거절·해결"
            desc="담당이 끝내기 전에 멈춘 횟수와, 넣기가 거절된 횟수, 해결 담당이 고친 결과를 채택한 수예요"
          >
            <div className="flex flex-col gap-[12px]">
              <Row
                label="끝내기 전에 멈춤"
                value={`${num(usage.stops.total)}번`}
                note={`작업 ${num(usage.stops.jobs)}건`}
              />
              <ul className="m-0 flex list-none flex-wrap gap-[6px] p-0">
                {usage.stops.byKind.map((s) => (
                  <li
                    key={s.kind}
                    className={cn(
                      "rounded-tag px-[8px] py-[3px] text-[13px] font-bold",
                      s.count > 0 ? "bg-check-bg text-check-text" : "bg-fill text-text-sub",
                    )}
                  >
                    {s.label} {num(s.count)}
                  </li>
                ))}
              </ul>
              {usage.stops.byAgent.length > 0 && (
                <span className="text-text-sub text-[13px]">
                  많이 멈춘 담당:{" "}
                  {usage.stops.byAgent
                    .slice(0, 4)
                    .map((s) => `${s.label} ${num(s.count)}`)
                    .join(" · ")}
                </span>
              )}
              <Row
                label="넣기 거절"
                value={`${num(usage.addRejections)}번`}
                note={`끝까지 못 넣은 항목 ${num(usage.rejectedLeft)}개`}
                divided
              />
              <Row
                label="해결 담당 채택"
                value={`${num(usage.resolver.adopted)} / ${num(usage.resolver.agents)}`}
                note={`채택률 ${pct(resolverRate)} · 대화 ${num(usage.resolver.conversations)}번`}
                divided
              />
            </div>
          </Card>
        </Grid>
      )}
      <Card
        title="비용이 큰 작업"
        desc="작업 하나의 비용 순이에요. 「추출 과정 보기」에서 담당별 호출·거절을 볼 수 있어요"
      >
        {data.topJobs.length === 0 ? (
          <span className="text-text-sub text-[14px]">사용량 비용이 집계된 작업이 없어요</span>
        ) : (
          <ol className="m-0 flex list-none flex-col p-0">
            {data.topJobs.map((j) => (
              <li
                key={j.jobId}
                className="border-b-line-soft flex flex-wrap items-center gap-x-[12px] gap-y-[6px] border-b border-solid py-[12px] text-[14px]"
              >
                <span className="w-[72px] flex-none text-right font-extrabold">
                  {usd(j.costUsd)}
                </span>
                <span
                  className={cn(
                    "rounded-tag flex-none px-[8px] py-[2px] text-[12px] font-extrabold",
                    GROUP_STYLE[j.statusGroup]?.tag ?? GROUP_STYLE.OTHER.tag,
                  )}
                >
                  {j.status}
                </span>
                <span className="min-w-0 flex-1 truncate font-semibold" title={j.title ?? ""}>
                  {j.title ?? "제목 없음"}
                  {j.sourceCode && (
                    <span className="text-text-sub font-medium"> · {j.sourceCode}</span>
                  )}
                </span>
                <span className="text-text-sub flex-none text-[13px]">{when(j.createdAt)}</span>
                <Link
                  href={`/admin/review/trace?job=${encodeURIComponent(j.jobId)}`}
                  className="bg-fill text-text hover:text-text inline-flex min-h-[36px] flex-none items-center rounded-sm px-[12px] text-[13px] font-bold no-underline"
                >
                  추출 과정 보기
                </Link>
              </li>
            ))}
          </ol>
        )}
      </Card>

      {ready && (
        <p className="text-text-sub m-0 text-[13px]">
          담당별 분석은 {usage.truncated ? "최근 " : ""}작업 기록 {num(usage.jobs)}건 기준입니다.
          입력 {num(usage.inputTokens)}토큰 중 캐시 {num(usage.cachedTokens)}토큰(
          {pct(usage.cachedRatio)})입니다.
        </p>
      )}
    </>
  );
}

function DailyBars({
  data,
  value,
  label,
}: {
  data: ExtractionStats["daily"];
  value: (d: ExtractionStats["daily"][number]) => number;
  label: (d: ExtractionStats["daily"][number]) => string;
}) {
  const max = Math.max(...data.map(value), 0);
  if (max === 0) return <span className="text-text-sub text-[14px]">이 기간에는 없어요</span>;
  // 날짜 표시는 처음·가운데·끝만 (90일이면 막대가 가늘어요)
  const marks = new Set([0, Math.floor((data.length - 1) / 2), data.length - 1]);
  return (
    <div className="flex flex-col gap-[6px]">
      <div className="flex h-[120px] items-end gap-[2px]" role="img" aria-label="하루별 막대">
        {data.map((d) => (
          <div key={d.date} className="group flex h-full min-w-0 flex-1 items-end" title={label(d)}>
            <div
              className="bg-brand group-hover:bg-brand-strong w-full rounded-t-[4px]"
              style={{ height: value(d) > 0 ? `${Math.max(3, (value(d) / max) * 100)}%` : 0 }}
            />
          </div>
        ))}
      </div>
      <div className="text-text-sub flex text-[11px]">
        {data.map((d, i) => (
          <span key={d.date} className="min-w-0 flex-1 text-center whitespace-nowrap">
            {marks.has(i) ? shortDay(d.date) : ""}
          </span>
        ))}
      </div>
    </div>
  );
}

function Stat({ label, value, note }: { label: string; value: string; note: string }) {
  return (
    <div className="rounded-card bg-surface flex flex-col gap-[8px] px-[24px] py-[22px]">
      <span className="text-text-sub text-[14px] font-semibold">{label}</span>
      <span className="tracking-h1 text-[32px] font-extrabold">{value}</span>
      <span className="text-text-sub text-[13px]">{note}</span>
    </div>
  );
}

function Row({
  label,
  value,
  note,
  divided,
}: {
  label: string;
  value: string;
  note: string;
  divided?: boolean;
}) {
  return (
    <div
      className={cn(
        "flex flex-wrap items-baseline justify-between gap-x-[12px]",
        divided && "border-line-soft border-t border-solid pt-[12px]",
      )}
    >
      <span className="text-text-sub text-[15px]">{label}</span>
      <span className="flex items-baseline gap-[8px]">
        <span className="text-text-sub text-[13px]">{note}</span>
        <span className="text-[22px] font-extrabold">{value}</span>
      </span>
    </div>
  );
}

function Card({
  title,
  desc,
  children,
}: {
  title: string;
  desc?: string;
  children: React.ReactNode;
}) {
  return (
    <section className="rounded-card bg-surface flex min-w-0 flex-col gap-[14px] px-[24px] py-[22px]">
      <div className="flex flex-col gap-[2px]">
        <h2 className="m-0 text-[17px] font-extrabold">{title}</h2>
        {desc && <span className="text-text-sub text-[13px]">{desc}</span>}
      </div>
      {children}
    </section>
  );
}

function Grid({ children }: { children: React.ReactNode }) {
  return (
    <div
      className="grid gap-[14px]"
      style={{ gridTemplateColumns: "repeat(auto-fit, minmax(320px, 1fr))" }}
    >
      {children}
    </div>
  );
}

function Bar({ share }: { share: number }) {
  return (
    <div className="bg-fill h-[10px] overflow-hidden rounded-[4px]">
      <div
        className="bg-brand h-full rounded-[4px]"
        style={{ width: `${Math.min(100, share)}%` }}
      />
    </div>
  );
}

function Empty({ text }: { text: string }) {
  return (
    <div className="rounded-card bg-surface text-text-sub px-[24px] py-[40px] text-center text-[15px]">
      {text}
    </div>
  );
}
