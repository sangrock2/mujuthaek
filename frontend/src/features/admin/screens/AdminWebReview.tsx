"use client";

import { Bot, ChevronRight, ExternalLink, Users } from "lucide-react";
import Link from "next/link";
import { useEffect, useRef, useState } from "react";
import { AdminTitle, AdminTitleRow } from "@/features/admin/components/AdminShell";
import { Badge } from "@/shared/ui/Badge";
import { checkNoticeApproval, decideReview, EMPTY_REVIEW, reviewMeta } from "@/features/admin/api";
import {
  useReviewDecided,
  useReviewDetail,
  useReviewPublication,
  useReviewQueue,
} from "@/features/admin/queries";
import { MOCK_TRACE_REVIEW_ID, traceJobOf } from "@/features/admin/trace";
import { ApiError } from "@/shared/lib/api/client";
import { cn } from "@/shared/lib/cn";
import { safeExternalUrl } from "@/shared/lib/safeUrl";
import { routes } from "@/shared/lib/routes";
import type { ReviewItem, ReviewReason, SourcePartKind } from "@/features/admin/mocks/admin";
import { USE_MOCKS } from "@/shared/lib/api/config";

const REASON: Record<ReviewReason, { label: string; tone: "ok" | "check" | "danger" }> = {
  must: { label: "필수 검수", tone: "ok" },
  low: { label: "검수 필요", tone: "check" },
  format: { label: "형식 오류", tone: "danger" },
};

const FILTERS: { key: "all" | ReviewReason; label: string }[] = [
  { key: "all", label: "전체" },
  { key: "must", label: "필수 검수" },
  { key: "low", label: "검수 필요" },
  { key: "format", label: "형식 오류" },
];

const partStyle: Record<SourcePartKind, string> = {
  ok: "bg-ok-bg text-ok-text font-bold",
  low: "bg-check-bg text-check-text font-bold",
  plain: "text-text-body-long font-normal",
};

const REJECT_REASONS = ["중복 공고", "원문과 다름", "서비스 대상 아님", "마감된 공고"];

type Done = "ok" | "no";

function groupKey(item: ReviewItem) {
  return item.noticeGroupId ?? item.id;
}

const SOURCE_KIND: Record<string, string> = {
  NOTICE: "원공고",
  CORRECTION: "정정공고",
  FOLLOW_UP: "후속 안내",
};

const PUBLICATION_TEXT: Record<string, string> = {
  PENDING: "공개 반영 대기 중",
  PUBLISHED: "공개됐어요",
  NEW_VERSION: "공개 공고가 갱신됐어요",
  APPROVAL_RECORDED: "기존 공개 내용에 승인 상태를 기록했어요",
  NO_CHANGE: "기존 공개 내용과 같아요",
  FOLLOW_UP_ATTACHED: "기존 공고에 후속 안내를 추가했어요",
  HELD: "공개 반영이 보류됐어요",
  STALE: "이미 더 최신 결과가 있어요",
  KEPT_APPROVED: "기존 승인 결과가 유지됐어요",
  KEPT_BASE_SOURCE: "기준 출처의 기존 내용이 유지됐어요",
  KEPT_CORRECTION: "기존 정정 내용이 유지됐어요",
  POLICY_JUDGMENT_SAVED: "정책 판정에 반영됐어요",
  HIDDEN: "사용자 화면에서 숨김 처리됐어요",
};

type ReviewReceipt = { text: string; eventId?: string | null; kind?: "notice" | "benefit" };

function ReviewReceiptStatus({ receipt }: { receipt: ReviewReceipt }) {
  const publication = useReviewPublication(receipt.kind, receipt.eventId);
  const result = publication.data;
  return (
    <div className="bg-ok-bg text-ok-text rounded-control flex flex-wrap items-center gap-[10px] px-[16px] py-[12px]">
      <span role="status">
        {receipt.text}
        {receipt.eventId && (
          <>
            {" "}
            ·{" "}
            {publication.isError
              ? "반영 상태를 조회하지 못했어요"
              : (PUBLICATION_TEXT[result?.outcome ?? "PENDING"] ?? "수신 처리 기록을 확인했어요")}
          </>
        )}
        {result?.version != null && receipt.kind === "notice" && <> · 공개 버전 {result.version}</>}
      </span>
      {result?.publicId && (
        <Link
          href={
            receipt.kind === "benefit"
              ? routes.benefit(result.publicId)
              : routes.notice(result.publicId)
          }
        >
          {receipt.kind === "benefit" ? "공개 혜택 보기" : "공개 공고 보기"}
        </Link>
      )}
      {receipt.eventId &&
        (publication.isError || !result || ["PENDING", "HELD"].includes(result.outcome)) && (
          <button
            type="button"
            disabled={publication.isFetching}
            onClick={() => void publication.refetch()}
          >
            반영 상태 다시 확인
          </button>
        )}
    </div>
  );
}

export function AdminWebReview() {
  const [filter, setFilter] = useState<"all" | ReviewReason>("all");
  // 사유로 거르기는 서버가 해요(대기열을 20건씩 이어 받아서, 받은 것만 거르면 뒤 페이지의 건이 빠져요)
  const queue = useReviewQueue(filter === "all" ? null : filter);
  const decided = useReviewDecided();
  const items = queue.items;

  const [selection, setSelection] = useState<{ group: string; member: string } | null>(null);
  const [done, setDone] = useState<ReadonlySet<string>>(new Set());
  const [receipt, setReceipt] = useState<ReviewReceipt | null>(null);
  const [edits, setEdits] = useState<Record<string, Record<string, string>>>({});
  const [rejectReason, setRejectReason] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [unconfirmed, setUnconfirmed] = useState(new Set<string>());
  const [error, setError] = useState<string | null>(null);

  const shown = items.filter((item) =>
    item.reviewMembers?.length
      ? item.reviewMembers.some((member) => !done.has(member.id))
      : !done.has(item.id),
  );
  const row = shown.find((i) => groupKey(i) === selection?.group) ?? shown[0] ?? EMPTY_REVIEW;
  const members = row.reviewMembers?.filter((member) => !done.has(member.id)) ?? [];
  const member = members.find((i) => i.id === selection?.member) ?? members[0];
  const memberId = member?.id ?? row.id;
  // 대기열 아래 끝이 보이면 다음 20건을 받아요
  const listRef = useRef<HTMLDivElement>(null);
  useEffect(() => {
    listRef.current?.scrollTo(0, 0);
  }, [filter]);
  const endRef = useRef<HTMLDivElement>(null);
  const { more, loadMore } = queue;
  useEffect(() => {
    const end = endRef.current;
    if (!end || !more) return;
    const seen = new IntersectionObserver((e) => e[0]?.isIntersecting && loadMore(), {
      root: listRef.current,
      rootMargin: "200px",
    });
    seen.observe(end);
    return () => seen.disconnect();
  }, [more, loadMore, items.length]);
  // 대기열 줄에는 원문·추출 결과가 없어요. 고른 건만 상세를 받아 채워요(목업은 줄에 다 있어요)
  const detail = useReviewDetail(memberId);
  const cur =
    detail.data ??
    (member ? { ...row, id: member.id, title: member.title, version: member.version } : row);
  /** 상세(승인·반려에 쓰는 칸 정보)를 받기 전에는 처리하지 않아요 */
  const ready = USE_MOCKS || !!detail.data;
  const editKey = cur.reviewedResult?.resultId ?? cur.id;
  const curEdits = edits[editKey] ?? {};
  const edited = Object.keys(curEdits).length > 0;
  const pending = Math.max(0, queue.total - (items.length - shown.length));
  const meta = reviewMeta.get(cur.id);
  const needsCheck = unconfirmed.has(cur.id);
  /** 건을 바꾸면 반려 사유·오류도 그 건 것이 아니므로 비워요 */
  const select = (group: ReviewItem, id?: string) => {
    setSelection({
      group: groupKey(group),
      member: id ?? group.reviewMembers?.find((i) => !done.has(i.id))?.id ?? group.id,
    });
    setRejectReason(null);
    setError(null);
  };

  /** 승인·반려는 되돌릴 수 없어 한 번 더 물어요 */
  const confirmText = (kind: Done) => {
    const changed = Object.keys(curEdits);
    return kind === "ok"
      ? `「${cur.title}」을(를) ${changed.length ? `고친 ${changed.length}칸(${changed.join(", ")})으로 ` : ""}승인할까요? 승인 결과를 저장하고 발행해요. 기존 공고 수정·후속 안내는 새 공고 수를 늘리지 않고, 마감 공고는 기본 목록에 나오지 않아요.`
      : `「${cur.title}」을(를) ${rejectReason ? `「${rejectReason}」 사유로 ` : "사유 없이 "}반려할까요?`;
  };

  const finish = async (kind: Done, checkOnly = false) => {
    if (busy || done.has(cur.id) || needsCheck !== checkOnly) {
      return;
    }
    if (!checkOnly && !window.confirm(confirmText(kind))) {
      return;
    }

    setBusy(true);
    setError(null);
    setReceipt(null);
    try {
      const result = checkOnly
        ? { checked: true as const, status: await checkNoticeApproval(cur.id) }
        : USE_MOCKS
          ? undefined
          : await decideReview(cur.id, kind === "ok", curEdits, rejectReason, cur.reviewedResult);
      if (result?.checked) {
        const pendingConfirmed = checkOnly && result.status === "PENDING";
        const approved = result.status === "APPROVED";
        setUnconfirmed((previous) => {
          const next = new Set(previous);
          if (approved || pendingConfirmed) {
            next.delete(cur.id);
          } else {
            next.add(cur.id);
          }
          return next;
        });
        if (!approved) {
          if (pendingConfirmed) {
            setError("아직 검수 대기 중이에요. 처리 기록을 확인한 뒤 승인해 주세요.");
          } else if (result.status === "REJECTED" || result.status === "SUPERSEDED") {
            setError("반려되었거나 새 문서로 대체됐어요. 대기열을 갱신합니다.");
            queue.reload();
          }
          return;
        }
      }

      setDone((previous) => new Set([...previous, cur.id]));
      setReceipt({
        text: result?.checked
          ? `「${cur.title}」의 승인 상태를 확인했어요. 공개 여부는 처리 기록에서 확인해 주세요.`
          : kind === "ok"
            ? `「${cur.title}」 승인 결과를 저장했어요.`
            : `「${cur.title}」을 반려했어요.`,
        eventId: result?.checked ? undefined : result?.eventId,
        kind: meta?.kind,
      });
      const nextMember = members.find((item) => item.id !== cur.id);
      const nextRow = shown[shown.indexOf(row) + 1] ?? shown.find((item) => item !== row);
      if (nextMember) select(row, nextMember.id);
      else if (nextRow) select(nextRow);
      else setSelection(null);
      decided(pending - (nextMember ? 0 : 1));
      void queue.refreshAfterDecision(cur.id).then((confirmed) => {
        if (confirmed)
          setDone((previous) => {
            const next = new Set(previous);
            next.delete(cur.id);
            return next;
          });
      });
    } catch (e) {
      if (meta?.kind === "benefit" && e instanceof ApiError && e.status === 409) {
        setRejectReason(null);
        setError("혜택 검수 결과가 변경됐어요. 최신 내용을 다시 확인해 주세요.");
        await detail.refetch();
        queue.reload();
        return;
      }

      setError(`처리하지 못했어요 · ${e instanceof Error ? e.message : String(e)}`);
    } finally {
      setBusy(false);
    }
  };

  /** 다음 건. 받은 마지막 건이면 다음 20건을 받고(받으면 그때 다시 눌러요), 다 받았으면 처음으로 */
  const goNext = () => {
    const idx = shown.indexOf(row);
    if (idx === shown.length - 1 && more) {
      loadMore();
      return;
    }
    const next = shown[(idx + 1) % shown.length];
    if (next) select(next);
  };

  const reason = REASON[cur.reason];
  // 원문 주소는 수집한 값이라 http·https일 때만 열어요 (2026-11-16 보안 감사 L-4)
  const sourceUrl = safeExternalUrl(reviewMeta.get(cur.id)?.detailUrl);

  return (
    <>
      <AdminTitleRow>
        <AdminTitle
          title="검수"
          desc="AI가 원문에서 뽑은 조건을 확인하고 서비스에 내보내요 · 필수 검수·형식 오류는 승인 전까지 안 보이고, 검수 필요는 이미 공개 중이며 보류 칸만 승인 전까지 안 보여요"
        />
      </AdminTitleRow>

      {receipt && <ReviewReceiptStatus receipt={receipt} />}

      <div className="flex flex-wrap items-start gap-[20px]">
        {/* 대기열·원문·추출 결과는 칸마다 따로 휠로 내려요(아래 건을 골라도 페이지를 다시 올리지 않게).
            대기열과 「검수 대상+원문·추출 결과」는 같은 높이라 아래 끝이 맞아요 */}
        <section
          aria-label="검수 대기열"
          className="rounded-card bg-surface flex h-[max(560px,calc(100dvh-150px))] min-w-0 flex-col overflow-hidden"
          style={{ flex: "1 1 290px" }}
        >
          <div className="flex flex-col gap-[12px] px-[18px] pt-[18px] pb-[12px]">
            <div className="flex items-center justify-between">
              <span className="text-[16px] font-extrabold">
                {queue.hasLoaded
                  ? `대기열 ${pending}건`
                  : queue.loading
                    ? "대기열 불러오는 중"
                    : "대기열 확인 필요"}
              </span>
              <span className="text-text-sub text-[13px]">공고·정책별 · 오래된 순</span>
            </div>
            <div role="group" aria-label="검수 사유" className="flex flex-wrap gap-[6px]">
              {FILTERS.map((f) => {
                const on = f.key === filter;
                return (
                  <button
                    key={f.key}
                    type="button"
                    aria-pressed={on}
                    disabled={busy}
                    onClick={() => setFilter(f.key)}
                    className={cn(
                      "rounded-pill min-h-[36px] cursor-pointer border-0 px-[12px] text-[13px] font-bold",
                      on ? "bg-text text-white" : "bg-fill text-text-sub",
                    )}
                  >
                    {f.label}
                  </button>
                );
              })}
            </div>
            {queue.failed && (
              <div role="alert" className="text-check-text flex flex-col gap-[8px] text-[13px]">
                <span>검수 목록을 불러오지 못했어요. 잠시 뒤 다시 시도해 주세요.</span>
                <button
                  type="button"
                  onClick={queue.reload}
                  disabled={queue.fetching}
                  className="text-brand-strong min-h-[36px] cursor-pointer self-start border-0 bg-transparent px-0 font-bold disabled:cursor-wait disabled:opacity-50"
                >
                  검수 목록 다시 불러오기
                </button>
              </div>
            )}
          </div>
          <div
            ref={listRef}
            className="flex min-h-0 flex-col overflow-x-hidden overflow-y-auto overscroll-contain [overflow-wrap:anywhere]"
          >
            {shown.map((q) => {
              const on = groupKey(q) === groupKey(row);
              const r = REASON[q.reason];
              const groupMembers = q.reviewMembers ?? [];
              return (
                <button
                  key={groupKey(q)}
                  type="button"
                  aria-pressed={on}
                  disabled={busy}
                  onClick={() => select(q)}
                  className={cn(
                    "border-t-line-soft text-text flex cursor-pointer flex-col gap-[6px] border-0 border-t border-l-4 border-solid py-[14px] pr-[18px] pl-[14px] text-left",
                    on ? "bg-row-selected border-l-brand" : "bg-surface border-l-transparent",
                  )}
                >
                  <span className="flex w-full items-center justify-between gap-[8px]">
                    <Badge tone={r.tone} size="xs">
                      {r.label}
                    </Badge>
                    <span className="text-text-sub text-[12px]">{q.age}</span>
                  </span>
                  <span className="text-[15px] font-bold">{q.title}</span>
                  <span className="text-text-sub text-[13px]">
                    {q.source} ·{" "}
                    {groupMembers.length > 1
                      ? `검수 문서 ${groupMembers.filter((item) => !done.has(item.id)).length}건 남음`
                      : "대기 중"}
                  </span>
                </button>
              );
            })}
            {shown.length === 0 && !more && (
              <p className="text-text-sub px-[18px] text-[14px]">검수할 항목이 없어요</p>
            )}
            {more && (
              <div
                ref={endRef}
                className="border-t-line-soft text-text-sub border-0 border-t border-solid px-[18px] py-[14px] text-[13px]"
              >
                {queue.loadingMore ? "더 불러오는 중이에요" : "아래로 내리면 더 불러와요"}
              </div>
            )}
          </div>
        </section>

        {/* 검수 건을 바꾸면 상세 영역을 통째로 새로 그려요(이전 건의 문단·칸이 남아 보이지 않게) */}
        {cur.id !== "empty" && (
          <div
            key={cur.id}
            className="flex min-w-0 flex-col gap-[16px]"
            style={{ flex: "999 1 600px" }}
          >
            <div className="flex h-[max(560px,calc(100dvh-150px))] flex-col gap-[16px]">
              <section
                aria-label="검수 대상"
                className="rounded-card bg-surface flex shrink-0 flex-wrap items-center justify-between gap-[12px] px-[26px] py-[22px]"
              >
                <div className="flex flex-col gap-[6px]">
                  <div className="flex flex-wrap gap-[6px]">
                    <Badge tone={reason.tone} size="md">
                      {reason.label}
                    </Badge>
                    <Badge tone="neutral" size="md" className="font-semibold">
                      {cur.kind}
                    </Badge>
                  </div>
                  <h2 className="tracking-title m-0 text-[22px] font-extrabold">{cur.title}</h2>
                  <span className="text-text-sub text-[14px]">
                    출처 {cur.source} · {cur.version} · 들어온 시각 {cur.received}
                  </span>
                </div>
                <div className="flex flex-wrap gap-[8px]">
                  {/* 공고 검수만: 추출 담당 에이전트들의 기록(혜택 정제는 다른 흐름이라 없어요). 목업은 예시 기록이 있는 공고 하나만 */}
                  {cur.id !== "empty" &&
                    (USE_MOCKS ? cur.id === MOCK_TRACE_REVIEW_ID : traceJobOf(cur.id)) && (
                      <Link
                        href={`/admin/review/trace?job=${encodeURIComponent(traceJobOf(cur.id) ?? cur.id)}`}
                        className="bg-fill text-text hover:text-text inline-flex min-h-[44px] items-center gap-[6px] rounded-sm px-[14px] text-[14px] font-bold no-underline"
                      >
                        <Bot size={16} aria-hidden />
                        추출 과정 보기
                      </Link>
                    )}
                  {sourceUrl && (
                    <a
                      href={sourceUrl}
                      target="_blank"
                      rel="noopener noreferrer"
                      className="bg-fill text-text hover:text-text inline-flex min-h-[44px] items-center gap-[6px] rounded-sm px-[14px] text-[14px] font-bold no-underline"
                    >
                      원문 사이트
                      <ExternalLink size={16} aria-hidden />
                    </a>
                  )}
                </div>
                {(row.reviewMembers?.length ?? 0) > 1 && (
                  <label className="flex w-full flex-col gap-[6px] text-[14px] font-semibold">
                    이 공고의 검수 문서
                    <select
                      className="border-line-soft bg-surface text-text min-h-[44px] w-full rounded-sm border px-[12px]"
                      value={memberId}
                      disabled={busy}
                      onChange={(event) => select(row, event.target.value)}
                    >
                      {members.map((item) => (
                        <option key={item.id} value={item.id}>
                          {SOURCE_KIND[item.sourceKind ?? ""] ?? "검수 문서"} · {item.title} ·{" "}
                          {item.version} · 대기 중
                        </option>
                      ))}
                    </select>
                  </label>
                )}
              </section>

              <div className="grid min-h-0 flex-1 auto-rows-[minmax(0,1fr)] grid-cols-[repeat(auto-fit,minmax(320px,1fr))] gap-[16px]">
                <section
                  aria-labelledby="src-h"
                  className="rounded-card bg-surface box-border flex min-h-0 min-w-0 flex-col gap-[12px] px-[24px] py-[22px]"
                >
                  <div className="flex items-center justify-between">
                    <h3 id="src-h" className="m-0 text-[17px] font-extrabold">
                      원문
                    </h3>
                    <span className="text-text-sub inline-flex gap-[10px] text-[12px]">
                      <span className="inline-flex items-center gap-[4px]">
                        <span className="bg-ok-bg size-[10px] rounded-[3px]" aria-hidden />
                        추출
                      </span>
                      <span className="inline-flex items-center gap-[4px]">
                        <span className="bg-check-bg size-[10px] rounded-[3px]" aria-hidden />
                        검수 필요
                      </span>
                    </span>
                  </div>
                  <div className="-mr-[12px] flex min-h-0 flex-col gap-[12px] overflow-x-hidden overflow-y-auto overscroll-contain pr-[12px] [overflow-wrap:anywhere]">
                    {!ready && cur.id !== "empty" && (
                      <p className="text-text-sub m-0 text-[15px]">
                        {detail.isError
                          ? "원문을 불러오지 못했어요 · 이미 처리된 건일 수 있어요. 새로고침해 주세요"
                          : "원문을 불러오는 중이에요"}
                      </p>
                    )}
                    {cur.paras.map((p) => (
                      <p
                        key={p.head}
                        className="text-text-body-long m-0 text-[15px] leading-[1.85]"
                      >
                        <strong className="text-text">{p.head}</strong>{" "}
                        {p.parts.map((s, i) => (
                          <span key={i} className={cn("rounded-[4px]", partStyle[s.kind])}>
                            {s.t}
                          </span>
                        ))}
                      </p>
                    ))}
                  </div>
                </section>

                <section
                  aria-labelledby="ex-h"
                  className="rounded-card bg-surface box-border flex min-h-0 min-w-0 flex-col gap-[12px] px-[24px] py-[22px]"
                >
                  <div className="flex items-center justify-between">
                    <h3 id="ex-h" className="m-0 text-[17px] font-extrabold">
                      AI 추출 결과
                    </h3>
                    <span className="text-text-sub text-[13px]">상태</span>
                  </div>
                  <div className="-mr-[12px] flex min-h-0 flex-col gap-[12px] overflow-x-hidden overflow-y-auto overscroll-contain py-[2px] pr-[12px] [overflow-wrap:anywhere]">
                    {cur.fields.map((f) => {
                      // 신뢰도 숫자 대신 백엔드 칸 상태(보류·확인 필요)로 표시해요
                      const low = f.status ? true : f.conf < 0.7;
                      const value = curEdits[f.label] ?? f.value;
                      // 백엔드가 칸별 수정을 받지 않는 칸(목록·묶음 등)은 읽기만
                      const readOnly = meta ? meta.fields[f.label]?.editable === false : false;
                      return (
                        <label
                          key={f.label}
                          className="grid items-center gap-[10px] text-[14px] font-bold"
                          style={{ gridTemplateColumns: "92px minmax(0, 1fr) 54px" }}
                        >
                          {f.label}
                          <input
                            type="text"
                            value={value}
                            readOnly={readOnly}
                            title={
                              readOnly
                                ? "여기서 고칠 수 없는 칸이에요. 다르면 반려해 주세요"
                                : undefined
                            }
                            onChange={(e) =>
                              setEdits({
                                ...edits,
                                [editKey]: { ...curEdits, [f.label]: e.target.value },
                              })
                            }
                            className={cn(
                              "text-text box-border min-h-[44px] min-w-0 rounded-sm border-solid px-[12px] text-[15px] font-medium",
                              low
                                ? "border-lowconf-line bg-lowconf-bg border-2"
                                : "border-line bg-surface border",
                            )}
                          />
                          <span
                            className={cn(
                              "text-right text-[13px] font-extrabold",
                              low ? "text-check-text" : "text-text-sub",
                            )}
                          >
                            {f.status === "HELD"
                              ? "보류"
                              : f.status === "CHECK"
                                ? "확인"
                                : f.status === "EMPTY"
                                  ? "값 없음"
                                  : ""}
                          </span>
                          {f.why && (
                            <span className="text-check-text col-start-2 col-end-4 text-[12px] font-medium">
                              {f.why}
                            </span>
                          )}
                        </label>
                      );
                    })}
                  </div>
                  <span className="text-text-sub border-line-soft border-t border-solid pt-[10px] text-[13px]">
                    보류: 확인 전까지 회원 화면·판정에 안 보이는 칸 · 확인: 확인이 필요한 칸 · 고친
                    칸은 &apos;수정 후 승인&apos;으로 저장돼요
                  </span>
                </section>
              </div>
            </div>

            <section
              aria-label="승인 영향"
              className="bg-brand-soft flex flex-wrap items-center gap-x-[16px] gap-y-[10px] rounded-[20px] px-[20px] py-[16px]"
            >
              <Users size={20} className="text-brand-strong" aria-hidden />
              <span className="text-brand-strong text-[15px]" style={{ flex: "1 1 300px" }}>
                <strong>승인하면</strong> {cur.impact}
              </span>
              <p className="text-text-sub m-0 basis-full text-[14px] leading-[1.6]">
                승인은 새 공고 추가와 다를 수 있어요. 이미 공개된 공고의 수정·후속 안내는 기존
                공고에 반영하고, 마감 공고는 기본 목록에서 제외해요. 다른 출처가 기준인 중복 공고는
                그 기준 출처의 내용을 유지할 수 있어요.
              </p>
            </section>

            <section
              aria-label="처리"
              className="rounded-card bg-surface flex flex-col gap-[14px] px-[24px] py-[20px]"
            >
              {(error || needsCheck) && (
                <div
                  role="alert"
                  className="rounded-control bg-fill text-text px-[16px] py-[12px] text-[14px] font-bold"
                >
                  {error ??
                    "승인 결과가 아직 확인되지 않았어요. 요청을 다시 보내지 않고 상태만 확인할 수 있어요."}
                </div>
              )}
              <div className="flex flex-wrap items-center gap-[8px]">
                <button
                  type="button"
                  onClick={() => finish("ok", needsCheck)}
                  disabled={busy || !ready || cur.id === "empty"}
                  className="rounded-control bg-brand min-h-[52px] cursor-pointer border-0 px-[22px] text-[16px] font-extrabold text-white"
                >
                  {needsCheck ? "승인 상태 다시 확인" : edited ? "수정 후 승인" : "승인"}
                </button>
                <button
                  type="button"
                  onClick={() => finish("no")}
                  disabled={busy || needsCheck || !ready || cur.id === "empty"}
                  className="rounded-control bg-fill text-text min-h-[52px] cursor-pointer border-0 px-[20px] text-[15px] font-bold"
                >
                  반려
                </button>
                <select
                  aria-label="반려 사유"
                  value={rejectReason ?? "반려 사유 선택"}
                  onChange={(e) => setRejectReason(e.target.selectedIndex ? e.target.value : null)}
                  className="rounded-control border-line bg-surface text-text min-h-[52px] border border-solid px-[14px] text-[15px]"
                >
                  <option>반려 사유 선택</option>
                  {REJECT_REASONS.map((r) => (
                    <option key={r}>{r}</option>
                  ))}
                </select>
                <span className="flex-1" />
                <button
                  type="button"
                  onClick={goNext}
                  disabled={busy}
                  className="rounded-control text-text-sub inline-flex min-h-[52px] cursor-pointer items-center gap-[4px] border-0 bg-transparent px-[12px] text-[15px] font-bold"
                >
                  다음 건
                  <ChevronRight size={18} aria-hidden />
                </button>
              </div>
            </section>

            <section
              aria-labelledby="log-h"
              className="rounded-card bg-surface flex flex-col gap-[6px] px-[24px] py-[20px]"
            >
              <h3 id="log-h" className="m-0 mb-[6px] text-[17px] font-extrabold">
                처리 기록
              </h3>
              {cur.log.map((l, i) => (
                <div
                  key={`${i}-${l.at}`}
                  className="border-line-soft grid gap-[12px] border-t border-solid py-[10px] text-[14px]"
                  style={{ gridTemplateColumns: "120px 80px minmax(0, 1fr)" }}
                >
                  <span className="text-text-sub">{l.at}</span>
                  <span className="font-bold">{l.who}</span>
                  <span>{l.text}</span>
                </div>
              ))}
            </section>
          </div>
        )}
      </div>
    </>
  );
}
