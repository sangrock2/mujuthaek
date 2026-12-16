type PriceRow = {
  supplyGroupId: string | null;
  houseType: string;
  targetGroups: string[];
  depositWon: number | null;
};

// 같은 주택형과 보증금도 단지·가격 대상이 다르면 서로 다른 행이에요
export function unitPriceKey(row: PriceRow) {
  if (!row.supplyGroupId || !row.houseType || !Array.isArray(row.targetGroups)) {
    return "";
  }

  return JSON.stringify([row.supplyGroupId, row.houseType, row.targetGroups, row.depositWon]);
}
