"use client";

import { ChevronDown, CircleAlert, ExternalLink, FileText, MapPin, Phone } from "lucide-react";
import { useEffect, useState } from "react";
import { DocumentChecklist } from "./DocumentChecklist";
import { PdfReviewLink } from "./PdfReviewList";
import { conditionReviewId, heldReviewId } from "@/features/notice/pdfReview";
import {
  categoryLabel,
  channelLabel,
  documentGroupLabel,
  formatDay,
  formatPeriod,
  formatWon,
  formatWonRange,
  sectionTitles,
  selectionLabel,
  visibleSections,
} from "@/features/notice/format";
import { cn } from "@/shared/lib/cn";
import type {
  EligibilityCategory,
  NoticeDoc,
  NoticeHousingType,
  NoticeScheduleItem,
  NoticeSectionKey,
  NoticeSelectionKind,
  PdfAnchor,
} from "@/features/notice/mocks/notice-doc";

type Variant = "web" | "mobile";

type SectionsProps = {
  doc: NoticeDoc;
  variant: Variant;
  /** 원문 PDF가 있을 때만: 해당 쪽 열기 (anchor: 그 쪽 근거가 어느 PDF의 어느 문장인지, 실제 응답만) */
  onOpenPage?: (page: number, label: string, anchor?: PdfAnchor) => void;
  onOpenReview?: (id: string) => void;
  reviewIds?: ReadonlySet<string>;
};

/** detail: 예외 조건. checking: 원문과 다시 확인하는 중 */
type FoldItem = {
  id: string;
  text: string;
  detail?: string;
  checking?: boolean;
  reviewId?: string;
};

/**
 * 분류별로 접어 둔 목록 (누가 신청할 수 있나요 · 어떻게 뽑나요). 분류마다 배지 하나에 첫 항목을 한 줄로 미리 보여주고, 누르면 항목이 한 칸씩 펼쳐져요
 */
function FoldGroups({
  groups,
  badge,
  web,
  onOpenReview,
}: {
  groups: { key: string; label: string; items: FoldItem[] }[];
  /** 배지 색 */
  badge: string;
  web: boolean;
  onOpenReview?: (id: string) => void;
}) {
  const shown = groups.filter((g) => g.items.length);
  const sub = web ? "text-[15px]" : "text-[14px]";
  return (
    <ul className="m-0 flex list-none flex-col gap-[7px] p-0">
      {shown.map((g) => (
        <li key={g.key} className="rounded-control border-line-soft overflow-hidden border">
          <details className="group">
            <summary className="group-open:bg-fill flex min-h-[48px] cursor-pointer list-none items-center gap-[9px] px-[10px] py-[9px] [&::-webkit-details-marker]:hidden">
              <span
                className={cn(
                  "rounded-tag flex-none px-[8px] py-[3px] text-center text-[12px] font-bold",
                  web ? "min-w-[56px]" : "min-w-[48px]",
                  badge,
                )}
              >
                {g.label}
              </span>
              <span className={cn(sub, "min-w-0 flex-1 truncate font-semibold")}>
                {g.items[0].text}
              </span>
              {g.items.some((e) => e.checking) && (
                <CircleAlert
                  size={16}
                  role="img"
                  aria-label="원문과 다시 확인하는 조건이 있어요"
                  className="text-check-text flex-none"
                />
              )}
              {g.items.length > 1 && (
                <span className="text-text-sub flex-none text-[13px] font-semibold">
                  {g.items.length}개
                </span>
              )}
              <ChevronDown
                size={18}
                aria-hidden
                className="text-text-sub flex-none transition-transform group-open:rotate-180"
              />
            </summary>
            <ul className="m-0 flex list-none flex-col gap-[6px] p-[8px]">
              {g.items.map((e) => (
                <li
                  key={e.id}
                  className="bg-bg rounded-tile flex flex-col gap-[4px] px-[14px] py-[10px]"
                >
                  <span className={cn(sub, "leading-[1.5]")}>{e.text}</span>
                  {e.detail && (
                    <span className="text-text-sub text-[13px] leading-[1.5] whitespace-pre-line">
                      예외 · {e.detail}
                    </span>
                  )}
                  {(e.checking || e.reviewId) && (
                    <div className="flex flex-wrap items-center gap-x-3">
                      {e.checking && (
                        <span className="text-check-text inline-flex items-center gap-[4px] text-[13px] font-semibold">
                          <CircleAlert size={14} aria-hidden />
                          원문과 다시 확인하는 중이에요
                        </span>
                      )}
                      {onOpenReview && e.reviewId && (
                        <PdfReviewLink id={e.reviewId} open={onOpenReview} />
                      )}
                    </div>
                  )}
                </li>
              ))}
            </ul>
          </details>
        </li>
      ))}
    </ul>
  );
}

/** 일정 목록 (공고 일정과 후속 안내 일정이 같이 써요) */
function ScheduleList({ items, web }: { items: NoticeScheduleItem[]; web: boolean }) {
  const sub = web ? "text-[15px]" : "text-[14px]";
  return (
    <ol className="m-0 flex list-none flex-col p-0">
      {items.map((s, i) => {
        const period = formatPeriod(s.start, s.end);
        const last = i === items.length - 1;
        return (
          <li key={s.id} className="relative flex gap-[14px] pb-[16px] last:pb-0">
            {!last && (
              <span
                aria-hidden
                className="bg-line absolute top-[16px] bottom-0 left-[4px] w-[2px]"
              />
            )}
            <span
              aria-hidden
              className={cn(
                "rounded-pill relative mt-[6px] size-[10px] flex-none",
                s.state === "done" && "bg-off",
                s.state === "now" && "bg-brand shadow-[0_0_0_4px_var(--color-brand-soft)]",
                s.state === "todo" && "bg-check-off",
              )}
            />
            <span className="flex min-w-0 flex-col gap-[3px]">
              <span
                className={cn(
                  sub,
                  "font-bold",
                  s.state === "done" && "text-text-sub font-semibold",
                )}
              >
                {s.label}
                {s.state === "now" && <span className="text-brand-strong"> · 오늘 일정</span>}
              </span>
              <span className={cn(sub, s.state === "done" && "text-text-sub")}>
                {period ?? "날짜 미정"}
              </span>
              {s.time && <span className="text-text-sub text-[13px]">{s.time}</span>}
              {s.note && <span className="text-text-sub text-[13px]">{s.note}</span>}
            </span>
          </li>
        );
      })}
    </ol>
  );
}

/** 게시일: 다른 화면과 같은 「10월 20일 (화)」, 올해가 아니면 연도도 */
const postedText = (ymd: string) =>
  formatDay(ymd, ymd.slice(0, 4) !== String(new Date().getFullYear()));

/** 원문과 다시 확인하는 내용(보류한 항목·확인 중인 조건)이 있을 때 맨 위에 알려요 */
export function NoticeHeldBanner({
  doc,
  variant,
  onOpenReview,
}: {
  doc: NoticeDoc;
  variant: Variant;
  onOpenReview?: (id: string) => void;
}) {
  const held = doc.held ?? [];
  if (!held.length) return null;
  const web = variant === "web";
  return (
    <div
      role="note"
      className={cn(
        "bg-check-bg rounded-tile flex gap-[10px]",
        web ? "px-[20px] py-[16px]" : "mx-[16px] px-[16px] py-[14px]",
      )}
    >
      <CircleAlert size={18} className="text-check-text mt-[2px] flex-none" aria-hidden />
      <div className="flex flex-col gap-[3px]">
        <span className="text-check-text text-[15px] font-bold">
          원문과 다시 확인하는 내용이 있어요
        </span>
        <span className="text-text text-[14px] leading-[1.5]">
          {held.map((h) => h.label).join(" · ")} 중 일부를 원문과 다시 확인하고 있어요. 확인이
          끝나기 전까지 빠지거나 바뀔 수 있으니 신청 전에 원문 공고를 꼭 확인하세요.
        </span>
        {onOpenReview && (
          <ul className="mt-1 flex list-none flex-wrap gap-x-4">
            {held.map(({ label }) => (
              <li key={label} className="flex items-center gap-2 text-[13px]">
                <span>{label}</span>
                <PdfReviewLink id={heldReviewId(label)} open={onOpenReview} />
              </li>
            ))}
          </ul>
        )}
      </div>
    </div>
  );
}

/** 가격 대상이 둘 이상일 때만 「가격 대상」 칸을 둬요 */
const hasTarget = (types: NoticeHousingType[]) => new Set(types.map((t) => t.target)).size > 1;

export const sectionId = (k: NoticeSectionKey) => `notice-${k}`;

/** 목차: 누르면 해당 섹션으로 내려가요 */
export function NoticeToc({ doc, variant }: { doc: NoticeDoc; variant: Variant }) {
  const keys = visibleSections(doc);
  const web = variant === "web";
  const [active, setActive] = useState<NoticeSectionKey>();
  useEffect(() => {
    let frame = 0;
    const update = () => {
      cancelAnimationFrame(frame);
      frame = requestAnimationFrame(() => {
        const sections = visibleSections(doc);
        const passed = sections.filter((key) => {
          const el = document.getElementById(sectionId(key));
          return el && el.getBoundingClientRect().top <= (web ? 160 : 132);
        });
        setActive(passed.at(-1));
      });
    };
    update();
    window.addEventListener("scroll", update, { passive: true });
    window.addEventListener("resize", update);
    return () => {
      cancelAnimationFrame(frame);
      window.removeEventListener("scroll", update);
      window.removeEventListener("resize", update);
    };
  }, [doc, web]);
  return (
    <nav
      aria-label="공고 목차"
      className={cn(
        "border-line-soft bg-surface sticky z-[1] flex gap-[5px] overflow-x-auto border",
        // 상단 바(웹 69px·모바일 56px) 바로 아래에 붙어요
        web
          ? "rounded-card top-[69px] px-[7px] py-[5px]"
          : "top-[56px] border-x-0 px-[13px] py-[5px]",
      )}
    >
      {keys.map((k) => (
        <a
          key={k}
          href={`#${sectionId(k)}`}
          aria-current={active === k ? "location" : undefined}
          className={cn(
            "rounded-pill bg-surface text-text-sub hover:text-text inline-flex flex-none items-center font-bold whitespace-nowrap no-underline",
            active === k && "bg-brand-soft text-brand-strong",
            web ? "min-h-[44px] px-[16px] text-[14px]" : "min-h-[44px] px-[14px] text-[13px]",
          )}
        >
          {sectionTitles[k].toc}
        </a>
      ))}
    </nav>
  );
}

/** 공고 원문을 목차별로 정리한 섹션들 */
export function NoticeSections({
  doc,
  variant,
  onOpenPage,
  onOpenReview,
  reviewIds,
}: SectionsProps) {
  const web = variant === "web";
  const keys = visibleSections(doc);
  const card = web
    ? "rounded-card-lg border-line-soft bg-surface flex flex-col gap-[16px] border px-[26px] py-[24px]"
    : "rounded-card border-line-soft bg-surface mx-3 flex flex-col gap-[12px] border px-[16px] py-[18px]";
  const sub = web ? "text-[15px]" : "text-[14px]";

  const heldKeys = new Set((doc.held ?? []).map((h) => h.key));
  const header = (k: NoticeSectionKey) => {
    const page = doc.pages[k];
    const { heading } = sectionTitles[k];
    return (
      <div className="flex items-center justify-between gap-[10px]">
        <span className="flex min-w-0 flex-wrap items-center gap-[8px]">
          <h2
            className={cn("tracking-title m-0 font-extrabold", web ? "text-[21px]" : "text-[17px]")}
          >
            {heading}
          </h2>
          {k === "eligibility" && doc.announcedOn && (
            <span className="text-text-sub text-[12px] font-semibold">
              모집공고일 {formatPeriod(doc.announcedOn, doc.announcedOn)}
            </span>
          )}
          {heldKeys.has(k) && (
            <span className="bg-check-bg text-check-text rounded-tag px-[8px] py-[3px] text-[12px] font-bold">
              일부 확인 중
            </span>
          )}
        </span>
        {page && onOpenPage && (
          <button
            type="button"
            onClick={() => onOpenPage(page, sectionTitles[k].toc, doc.anchors?.[k])}
            className="text-brand-strong inline-flex min-h-[44px] flex-none cursor-pointer items-center gap-[4px] border-0 bg-transparent p-0 text-[13px] font-bold"
          >
            <FileText size={15} aria-hidden />
            원문 p.{page}
          </button>
        )}
      </div>
    );
  };

  const body: Record<NoticeSectionKey, () => React.ReactNode> = {
    eligibility: () => (
      <FoldGroups
        web={web}
        badge="bg-fill text-text-sub"
        onOpenReview={onOpenReview}
        groups={(Object.keys(categoryLabel) as EligibilityCategory[]).map((category) => ({
          key: category,
          label: categoryLabel[category],
          items: doc.eligibility
            .filter((e) => e.category === category)
            .map((e) => {
              const id = conditionReviewId(e.id);
              return { ...e, reviewId: onOpenReview && reviewIds?.has(id) ? id : undefined };
            }),
        }))}
      />
    ),

    housing: () => (
      <div className="flex flex-col gap-[16px]">
        {doc.housing.map((h) => (
          <div key={h.id} className="flex flex-col gap-[10px]">
            <div className="flex flex-col gap-[2px]">
              <span className={cn("font-extrabold", web ? "text-[17px]" : "text-[16px]")}>
                {h.complexName}
              </span>
              <span className="text-text-sub inline-flex items-center gap-[4px] text-[13px]">
                <MapPin size={14} aria-hidden />
                {h.address}
              </span>
            </div>
            {web ? (
              <div className="overflow-x-auto">
                <table className="w-full min-w-[520px] border-collapse text-[15px]">
                  <thead>
                    <tr className="text-text-sub text-left text-[13px]">
                      {[
                        "주택형",
                        "전용면적",
                        ...(hasTarget(h.types) ? ["가격 대상"] : []),
                        "모집",
                        "보증금",
                        "월 임대료",
                      ].map((t, i, all) => (
                        <th
                          key={t}
                          className={cn(
                            "border-line border-b border-solid px-[12px] py-[10px] font-semibold",
                            i >= all.length - 3 && "text-right",
                          )}
                        >
                          {t}
                        </th>
                      ))}
                    </tr>
                  </thead>
                  <tbody>
                    {h.types.map((t, i) => {
                      const td = cn("px-[12px] py-[14px]", t.mine && "font-bold");
                      return (
                        <tr key={`${t.code}-${i}`} className={cn(t.mine && "bg-brand-soft")}>
                          <td className={cn(td, "font-bold", t.mine && "rounded-l-[12px]")}>
                            {t.code}
                            {t.checkTarget && (
                              <span className="text-text-sub block text-[12px] font-normal">
                                대상 확인 필요
                              </span>
                            )}
                          </td>
                          <td className={td}>{t.areaSqm === null ? "–" : `${t.areaSqm}㎡`}</td>
                          {hasTarget(h.types) && <td className={td}>{t.target ?? "–"}</td>}
                          <td className={cn(td, "text-right")}>
                            {t.offered === null ? "–" : `${t.offered}호`}
                          </td>
                          <td className={cn(td, "text-right")}>
                            {formatWonRange(t.depositWon, t.depositMaxWon)}
                          </td>
                          <td className={cn(td, "text-right", t.mine && "rounded-r-[12px]")}>
                            {formatWonRange(t.monthlyRentWon, t.monthlyRentMaxWon)}
                          </td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>
            ) : (
              h.types.map((t, i) => (
                <div
                  key={`${t.code}-${i}`}
                  className={cn(
                    "rounded-tile flex items-center justify-between gap-[10px] p-[14px]",
                    t.mine ? "bg-brand-soft" : "bg-bg",
                  )}
                >
                  <span className="flex flex-col gap-[2px]">
                    <span className="text-[16px] font-extrabold">
                      {t.code}
                      {t.areaSqm !== null && ` · ${t.areaSqm}㎡`}
                    </span>
                    <span
                      className={cn("text-[13px]", t.mine ? "text-brand-strong" : "text-text-sub")}
                    >
                      {[
                        hasTarget(h.types) && t.target,
                        t.offered !== null && `${t.offered}호`,
                        t.mine && "신청 가능",
                        t.checkTarget && "대상 확인 필요",
                      ]
                        .filter(Boolean)
                        .join(" · ")}
                    </span>
                  </span>
                  <span className="text-right text-[14px] font-bold">
                    {formatWonRange(t.depositWon, t.depositMaxWon)}
                    <br />월 {formatWonRange(t.monthlyRentWon, t.monthlyRentMaxWon)}
                  </span>
                </div>
              ))
            )}
            {h.types
              .filter((t) => t.contractWon && t.balanceWon)
              .map((t, i) => (
                <span key={`${t.code}-${i}`} className="text-text-sub text-[13px]">
                  {h.types.length > 1 && `${t.code} · `}보증금 = 계약금 {formatWon(t.contractWon!)}{" "}
                  + 잔금 {formatWon(t.balanceWon!)}
                </span>
              ))}
            {(h.basis || h.types.some((t) => t.mine)) && (
              <span className="text-text-sub text-[13px]">
                {[
                  h.basis,
                  h.types.some((t) => t.mine) && "초록색은 내 조건으로 신청할 수 있는 주택형이에요",
                ]
                  .filter(Boolean)
                  .join(" · ")}
              </span>
            )}
          </div>
        ))}
      </div>
    ),

    schedule: () => (
      <>
        <ScheduleList items={doc.schedule} web={web} />
        {/* 후속 안내(일정만 바꾼 정정 등)의 날짜는 위 일정에 반영되지 않아요: 따로 알려요 */}
        {(doc.followUps ?? []).some((f) => f.schedule.length > 0) && (
          <a
            href={`#${sectionId("followUps")}`}
            className="text-brand-strong inline-flex items-center gap-[4px] text-[13px] font-bold no-underline"
          >
            <CircleAlert size={14} aria-hidden />
            바뀐 일정이 후속 안내에 있을 수 있어요. 후속 안내도 확인하세요
          </a>
        )}
      </>
    ),

    followUps: () => (
      <ul className="m-0 flex list-none flex-col gap-[12px] p-0">
        {(doc.followUps ?? []).map((f) => (
          <li
            key={f.id}
            className="bg-bg rounded-tile flex flex-col gap-[12px] px-[16px] py-[14px]"
          >
            <span className="flex flex-col gap-[2px]">
              {f.url ? (
                <a
                  href={f.url}
                  target="_blank"
                  rel="noopener noreferrer"
                  className="text-text hover:text-text inline-flex items-start gap-[6px] text-[15px] font-bold no-underline"
                >
                  <span className="min-w-0">{f.title}</span>
                  <ExternalLink size={15} className="mt-[3px] flex-none" aria-hidden />
                </a>
              ) : (
                <span className="text-[15px] font-bold">{f.title}</span>
              )}
              {f.postedOn && (
                <span className="text-text-sub text-[13px]">{postedText(f.postedOn)} 게시</span>
              )}
            </span>
            {f.schedule.length > 0 && <ScheduleList items={f.schedule} web={web} />}
          </li>
        ))}
      </ul>
    ),

    apply: () => {
      const { apply } = doc;
      const rows = [
        apply.channel && { label: "방법", value: channelLabel[apply.channel] },
        apply.place && { label: "장소", value: `${apply.place.name} · ${apply.place.address}` },
        apply.hours && { label: "시간", value: apply.hours },
      ].filter(Boolean) as { label: string; value: string }[];
      return (
        <div className="flex flex-col gap-[14px]">
          {apply.method && <p className={cn(sub, "m-0 leading-[1.6]")}>{apply.method}</p>}
          {rows.length > 0 && (
            <dl className="bg-bg rounded-tile m-0 flex flex-col gap-[8px] px-[16px] py-[14px]">
              {rows.map((r) => (
                <div key={r.label} className="flex gap-[12px] text-[14px]">
                  <dt className="text-text-sub w-[32px] flex-none">{r.label}</dt>
                  <dd className="m-0 font-semibold">{r.value}</dd>
                </div>
              ))}
            </dl>
          )}
          {apply.url && (
            <a
              href={apply.url}
              target="_blank"
              rel="noopener noreferrer"
              className="rounded-control bg-brand inline-flex min-h-[48px] items-center justify-center gap-[6px] self-start px-[18px] text-[15px] font-bold text-white no-underline hover:text-white"
            >
              <ExternalLink size={17} aria-hidden />
              신청 사이트 열기
            </a>
          )}
          {apply.documents.length > 0 && (
            <div className="flex flex-col gap-[8px]">
              <span className={cn("font-extrabold", web ? "text-[17px]" : "text-[15px]")}>
                준비할 서류
              </span>
              <p className="text-text-sub m-0 text-[14px] leading-[1.6]">
                아래 목록은 모두에게 필수인 서류가 아니에요. 각 서류의 제출 대상·시점을 확인해
                주세요. 신청·선정 후·계약 때 내는 서류와 대체 서류가 함께 있을 수 있어요.
              </p>
              {apply.documents.map((g) => (
                <details
                  key={g.group}
                  open={g.group === "COMMON"}
                  className="rounded-tile border-line-soft border border-solid"
                >
                  <summary className="flex min-h-[48px] cursor-pointer items-center justify-between gap-[8px] px-[16px] text-[15px] font-bold">
                    {documentGroupLabel[g.group]}
                    <span className="text-text-sub text-[13px] font-semibold">
                      {g.items.length}개
                    </span>
                  </summary>
                  <DocumentChecklist items={g.items} />
                </details>
              ))}
            </div>
          )}
        </div>
      );
    },

    selection: () => (
      <FoldGroups
        web={web}
        badge="bg-rank-bg text-rank-text"
        groups={(Object.keys(selectionLabel) as NoticeSelectionKind[]).map((kind) => ({
          key: kind,
          label: selectionLabel[kind],
          items: doc.selection.filter((r) => r.kind === kind),
        }))}
      />
    ),

    cautions: () => (
      <ul className="m-0 flex list-none flex-col gap-[8px] p-0">
        {doc.cautions.map((c) => (
          <li key={c.id} className="bg-check-bg rounded-tile flex gap-[10px] px-[16px] py-[14px]">
            <CircleAlert size={18} className="text-check-text mt-[2px] flex-none" aria-hidden />
            <span className="flex flex-col gap-[3px]">
              <span className="text-check-text text-[15px] font-bold">{c.title}</span>
              <span className="text-text text-[14px] leading-[1.5]">{c.text}</span>
            </span>
          </li>
        ))}
      </ul>
    ),

    living: () => (
      <ul className="m-0 flex list-none flex-col p-0">
        {doc.living.map((l, i) => (
          <li
            key={l.id}
            className={cn(
              "flex flex-col gap-[3px] py-[12px]",
              i < doc.living.length - 1 && "border-line-soft border-b border-solid",
            )}
          >
            <span className="text-[15px] font-bold">{l.title}</span>
            <span className="text-text-sub text-[14px] leading-[1.5]">{l.text}</span>
          </li>
        ))}
      </ul>
    ),

    contacts: () => (
      <ul className="m-0 flex list-none flex-col gap-[8px] p-0">
        {doc.contacts.map((c) => (
          <li
            key={c.id}
            className="bg-bg rounded-tile flex items-center justify-between gap-[12px] px-[16px] py-[12px]"
          >
            <span className="flex min-w-0 flex-col gap-[2px]">
              <span className="text-[15px] font-bold">{c.name}</span>
              <span className="text-text-sub text-[13px]">{c.desc}</span>
            </span>
            {c.phone && (
              <a
                href={`tel:${c.phone}`}
                className="bg-surface text-text hover:text-text inline-flex min-h-[44px] flex-none items-center gap-[6px] rounded-sm px-[14px] text-[14px] font-bold no-underline"
              >
                <Phone size={16} aria-hidden />
                {c.phone}
              </a>
            )}
          </li>
        ))}
      </ul>
    ),
  };

  return (
    <>
      {keys.map((k) => (
        <section
          key={k}
          id={sectionId(k)}
          aria-label={sectionTitles[k].heading}
          className={cn(card, web ? "scroll-mt-[136px]" : "scroll-mt-[112px]")}
        >
          {header(k)}
          {body[k]()}
        </section>
      ))}
    </>
  );
}
