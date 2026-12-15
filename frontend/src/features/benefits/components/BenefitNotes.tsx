import type { Benefit } from "@/features/benefits/mocks/benefits";

export function BenefitNotes({ overlap, priority }: Pick<Benefit, "overlap" | "priority">) {
  if (!overlap && !priority) {
    return null;
  }

  return (
    <dl className="m-0 grid gap-[8px] text-[14px] leading-[1.5]">
      {overlap && (
        <div className="rounded-control bg-check-bg text-check-text px-[14px] py-[12px]">
          <dt className="font-extrabold">함께 못 받는 혜택</dt>
          <dd className="m-0 mt-[4px] font-semibold">{overlap}</dd>
        </div>
      )}
      {priority && (
        <div className="rounded-control bg-bg text-text px-[14px] py-[12px]">
          <dt className="font-extrabold">선정 우선순위</dt>
          <dd className="m-0 mt-[4px] font-semibold">{priority}</dd>
        </div>
      )}
    </dl>
  );
}
