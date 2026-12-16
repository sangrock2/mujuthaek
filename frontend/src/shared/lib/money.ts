// 만 원 단위 입력을 원으로 바꿔요. 소수부를 4자리로 맞춰 원 단위에서 반올림 오차를 피합니다.
export function parseManWon(value: string): number | null {
  const text = value.trim();
  if (!/^(?:\d+|\d{1,3}(?:,\d{3})+)(?:\.\d{1,4})?$/.test(text)) {
    return null;
  }

  const [whole, fraction = ""] = text.split(".");
  const won = Number(whole.replaceAll(",", "") + fraction.padEnd(4, "0"));

  return Number.isSafeInteger(won) ? won : null;
}

/** 원 단위 금액을 억 · 만 · 원으로 표시해요. */
export function formatWon(won: number): string {
  const amount = Math.round(Math.abs(won));
  const eok = Math.floor(amount / 100_000_000);
  const man = Math.floor((amount % 100_000_000) / 10_000);
  const rest = amount % 10_000;
  const parts: string[] = [];
  if (eok) parts.push(`${eok.toLocaleString("ko-KR")}억`);
  if (man) parts.push(`${man.toLocaleString("ko-KR")}만`);
  if (rest || !parts.length) parts.push(`${rest.toLocaleString("ko-KR")}원`);
  else parts[parts.length - 1] += " 원";
  return `${won < 0 ? "−" : ""}${parts.join(" ")}`;
}
