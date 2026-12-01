"use client";

import { QueryFeedback } from "@/shared/states/QueryFeedback";

import { useState } from "react";
import { ChevronDown, CircleCheck, CircleX, FileText } from "lucide-react";
import { VerdictBadge, verdictLabel } from "@/shared/ui/Badge";
import { CheckAction } from "@/shared/ui/CheckAction";
import { PdfReviewLink } from "@/features/notice/components/PdfReviewList";
import { judgedReviewId } from "@/features/notice/pdfReview";
import type { JudgedItem, JudgedTarget, NoticeJudgment } from "@/features/notice/judgment";
import { cn } from "@/shared/lib/cn";

type Props = {
  judgment: NoticeJudgment | null;
  loading: boolean;
  error: boolean;
  variant: "web" | "mobile";
  // 근거 원문 열기 (쪽)
  onOpenOriginal: (page?: number) => void;
  onOpenReview?: (id: string) => void;
};

type Review = { targetId: string; open?: Props["onOpenReview"] };

function Status({
  item,
  web,
  onOpenOriginal,
  review,
}: {
  item: JudgedItem;
  web: boolean;
  onOpenOriginal: Props["onOpenOriginal"];
  review: Review;
}) {
  const text = web ? "text-[15px]" : "text-[14px]";

  if (item.status === "met") {
    return (
      <span
        className={cn(
          "text-brand-strong inline-flex flex-none items-center gap-[5px] font-bold",
          text,
        )}
      >
        {web && <CircleCheck size={19} aria-hidden />}
        충족
      </span>
    );
  }

  if (item.status === "notMet") {
    return (
      <span
        className={cn("text-text-sub inline-flex flex-none items-center gap-[5px] font-bold", text)}
      >
        {web && <CircleX size={19} aria-hidden />}
        해당 안 돼요
      </span>
    );
  }
  if (item.inputHref) return <CheckAction inputHref={item.inputHref} web={web} />;
  if (review.open) return null;
  return <CheckAction web={web} onReview={() => onOpenOriginal(item.page)} />;
}

function Row({
  item,
  last,
  web,
  onOpenOriginal,
  review,
}: {
  item: JudgedItem;
  last: boolean;
  web: boolean;
  onOpenOriginal: Props["onOpenOriginal"];
  review: Review;
}) {
  return (
    <div
      className={cn(
        "flex items-center justify-between gap-[10px]",
        web ? "py-[12px]" : item.status === "met" ? "py-[11px]" : "py-[8px]",
        !last && "border-line-soft border-b border-solid",
      )}
    >
      <span className="flex min-w-0 flex-col gap-[2px]">
        <span className="text-[15px]">{web ? item.label : (item.shortLabel ?? item.label)}</span>
        {item.reason && item.status !== "met" && (
          <span className="text-text-sub text-[13px] leading-[1.4]">{item.reason}</span>
        )}
      </span>
      <span className="flex shrink-0 flex-col items-end">
        <Status item={item} web={web} onOpenOriginal={onOpenOriginal} review={review} />
        {item.status === "unknown" && review.open && (
          <PdfReviewLink id={judgedReviewId(review.targetId, item.id)} open={review.open} />
        )}
      </span>
    </div>
  );
}

// 충족·해당 안 됨으로 확실히 판정된 조건만 펼쳐 두고, 확인이 필요한 조건은 접어 둬요
function Items({
  items,
  web,
  onOpenOriginal,
  review,
}: {
  items: JudgedItem[];
  web: boolean;
  onOpenOriginal: Props["onOpenOriginal"];
  review: Review;
}) {
  const decided = items.filter((i) => i.status !== "unknown");
  const unsure = items.filter((i) => i.status === "unknown");

  return (
    <>
      {decided.map((item, i) => (
        <Row
          key={item.id}
          item={item}
          web={web}
          onOpenOriginal={onOpenOriginal}
          review={review}
          last={i === decided.length - 1 && !unsure.length}
        />
      ))}
      {!decided.length && (
        <p className="text-text-sub m-0 py-[10px] text-[14px]">
          입력을 보완할 조건과 원문에서 확인할 조건을 아래에서 나눠 안내해요
        </p>
      )}
      {unsure.length > 0 && (
        <details className="group" open={!decided.length}>
          <summary className="text-check-text flex min-h-[44px] cursor-pointer list-none items-center justify-between gap-[8px] text-[14px] font-bold [&::-webkit-details-marker]:hidden">
            확인이 필요한 조건 {unsure.length}개
            <ChevronDown
              size={18}
              aria-hidden
              className="flex-none transition-transform group-open:rotate-180"
            />
          </summary>
          <p className="text-text-sub m-0 py-[8px] text-[13px] leading-[1.6]">
            {unsure.filter((item) => item.inputHref).length}개는 조건 입력으로 확인할 수 있어요.
            나머지는 원문·기관 확인이 필요해 개인정보를 더 입력해도 해결되지 않을 수 있어요.
          </p>
          {unsure.map((item, i) => (
            <Row
              key={item.id}
              item={item}
              web={web}
              last={i === unsure.length - 1}
              onOpenOriginal={onOpenOriginal}
              review={review}
            />
          ))}
        </details>
      )}
    </>
  );
}

// 대상이 이보다 많으면 칩 대신 셀렉트 (40개 넘는 공고도 있어요)
const MAX_CHIPS = 6;

// 「일반공급 1순위 가목」처럼 앞 낱말이 같은 대상이 둘 이상이면 그 낱말로 묶어요
function targetGroups(targets: JudgedTarget[]) {
  const head = (name: string) => name.split(" ")[0];
  const counts = new Map<string, number>();

  for (const t of targets) {
    counts.set(head(t.name), (counts.get(head(t.name)) ?? 0) + 1);
  }

  const groups = new Map<string, JudgedTarget[]>();

  for (const t of targets) {
    const key = (counts.get(head(t.name)) ?? 0) > 1 ? head(t.name) : "그 밖의 대상";
    groups.set(key, [...(groups.get(key) ?? []), t]);
  }

  return [...groups.entries()];
}

function TargetSelect({
  targets,
  value,
  onChange,
}: {
  targets: JudgedTarget[];
  value: string | undefined;
  onChange: (id: string) => void;
}) {
  return (
    <label className="flex flex-col gap-[6px] pt-[4px] pb-[8px]">
      <span className="text-text-sub text-[13px]">
        공급 대상 {targets.length}개 · 유리한 대상부터
      </span>
      <span className="relative flex">
        <select
          value={value}
          onChange={(e) => onChange(e.target.value)}
          className="bg-fill text-text min-h-[44px] w-full cursor-pointer appearance-none truncate rounded-[12px] border-0 pr-[40px] pl-[14px] text-[15px] font-bold"
        >
          {targetGroups(targets).map(([group, items]) => (
            <optgroup key={group} label={group}>
              {items.map((t) => (
                <option key={t.id} value={t.id}>
                  {t.name} · {verdictLabel[t.verdict]}
                </option>
              ))}
            </optgroup>
          ))}
        </select>
        <ChevronDown
          size={18}
          aria-hidden
          className="text-text-sub pointer-events-none absolute top-1/2 right-[14px] -translate-y-1/2"
        />
      </span>
    </label>
  );
}

/** 공고 상세 › 내 자격: 공급 대상별 조건 체크 (✓ 충족 · ? 확인 필요 · ✗ 해당 안 됨) */
export function EligibilityCard({
  judgment,
  loading,
  error,
  variant,
  onOpenOriginal,
  onOpenReview,
}: Props) {
  const web = variant === "web";
  const [picked, setPicked] = useState<string | null>(null);
  const targets = judgment?.targets ?? [];
  const target = targets.find((t) => t.id === picked) ?? targets[0];
  const Heading = web ? "h2" : "h3";
  const firstPage = target?.items.find((i) => i.page)?.page;

  return (
    <section
      aria-labelledby="eligibility-h"
      className={cn(
        "bg-surface flex flex-col",
        web
          ? "rounded-card-lg px-[26px] pt-[26px] pb-[18px]"
          : "rounded-card mx-[16px] px-[20px] pt-[16px] pb-[6px]",
      )}
    >
      <div className={cn("flex items-center justify-between", web && "mb-[6px]")}>
        <Heading
          id="eligibility-h"
          className={cn(
            "m-0 scroll-mt-28 font-extrabold",
            web ? "tracking-title text-[20px]" : "text-[17px]",
          )}
        >
          내 자격
        </Heading>
        <button
          type="button"
          onClick={() => onOpenOriginal(firstPage)}
          className={cn(
            "inline-flex min-h-[44px] cursor-pointer items-center gap-[4px] border-0 bg-transparent p-0 text-[14px] font-bold",
            web ? "text-brand-strong" : "text-brand",
          )}
        >
          {web && <FileText size={16} aria-hidden />}
          근거 원문
        </button>
      </div>

      {(loading || error) && (
        <QueryFeedback error={error} label="판정" queryKey={["notice", "evaluate"]} />
      )}
      {judgment?.reason && (
        <p className="text-text-sub m-0 py-[12px] text-[15px] leading-[1.5]">{judgment.reason}</p>
      )}

      {targets.length > MAX_CHIPS ? (
        <TargetSelect targets={targets} value={target?.id} onChange={setPicked} />
      ) : (
        targets.length > 1 && (
          <div
            role="group"
            aria-label="공급 대상"
            className={cn(
              "flex gap-[6px] pt-[4px] pb-[8px]",
              web ? "flex-wrap" : "-mx-[4px] overflow-x-auto px-[4px]",
            )}
          >
            {targets.map((t) => {
              const on = t.id === target?.id;

              return (
                <button
                  key={t.id}
                  type="button"
                  aria-pressed={on}
                  onClick={() => setPicked(t.id)}
                  className={cn(
                    "rounded-pill inline-flex min-h-[44px] flex-none cursor-pointer items-center border-0 px-[14px] text-[13px] whitespace-nowrap",
                    on ? "bg-text font-bold text-white" : "bg-fill text-text-sub font-semibold",
                  )}
                >
                  {t.name}
                </button>
              );
            })}
          </div>
        )
      )}

      {target && (targets.length > 1 || target.counts.notMet + target.counts.unknown > 0) && (
        <div className="flex flex-wrap items-center gap-[8px] pb-[4px]">
          <VerdictBadge verdict={target.verdict} size={web ? "md" : "sm"} />
          <span className="text-text-sub text-[13px]">
            {[
              `조건 ${target.items.length}개`,
              target.counts.met && `충족 ${target.counts.met}`,
              target.counts.unknown && `확인 필요 ${target.counts.unknown}`,
              target.counts.notMet && `해당 안 됨 ${target.counts.notMet}`,
            ]
              .filter(Boolean)
              .join(" · ")}
          </span>
        </div>
      )}

      {target && (
        <Items
          items={target.items}
          web={web}
          onOpenOriginal={onOpenOriginal}
          review={{ targetId: target.id, open: onOpenReview }}
        />
      )}
    </section>
  );
}
