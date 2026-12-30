/* eslint-disable @typescript-eslint/no-require-imports -- focused TypeScript/SSR regression runner */
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const Module = require("node:module");
const { test } = require("node:test");
const ts = require("typescript");
const React = require("react");
const { renderToStaticMarkup } = require("react-dom/server");
const root = path.resolve(__dirname, "../src");
const resolve = Module._resolveFilename;
Module._resolveFilename = function (name, parent, ...args) {
  return resolve.call(
    this,
    name.startsWith("@/") ? path.join(root, name.slice(2)) : name,
    parent,
    ...args,
  );
};
for (const ext of [".ts", ".tsx"]) {
  require.extensions[ext] = (module, filename) => {
    const { outputText } = ts.transpileModule(fs.readFileSync(filename, "utf8"), {
      fileName: filename,
      compilerOptions: {
        target: ts.ScriptTarget.ES2017,
        module: ts.ModuleKind.CommonJS,
        jsx: ts.JsxEmit.ReactJSX,
        esModuleInterop: true,
      },
    });
    module._compile(outputText, filename);
  };
}
let snapshot = { status: "ready", device: null, session: null };
let criteria;
const load = Module._load;
Module._load = function (name, parent, ...args) {
  if (name === "next/navigation") return { usePathname: () => "/notices/public-notice" };
  const filename = Module._resolveFilename(name, parent);
  if (filename === path.join(root, "features/conditions/store.ts"))
    return { useConditions: () => snapshot };
  if (filename === path.join(root, "features/eligibility/criteria.ts"))
    return { useCriteria: () => ({ data: criteria }) };
  return load.call(this, name, parent, ...args);
};
const {
  PersonalizationSummary,
} = require("../src/features/conditions/components/PersonalizationSummary.tsx");
const { BenefitEmptyState } = require("../src/features/benefits/components/BenefitEmptyState.tsx");
const { CheckAction } = require("../src/shared/ui/CheckAction.tsx");
const { EligibilityCard } = require("../src/features/notice/components/EligibilityCard.tsx");
const { DocumentChecklist } = require("../src/features/notice/components/DocumentChecklist.tsx");
const { documentsBySubmission } = require("../src/features/notice/documents.ts");
const { inputHrefOf, profileStepOf } = require("../src/features/conditions/needs.ts");
const { defaultDevice } = require("../src/features/profile/defaults.ts");
const { toListing } = require("../src/features/homes/search.ts");
const { toNotice } = require("../src/features/notice/detail.ts");
const { toJudgment, withMine } = require("../src/features/notice/judgment.ts");
const { toUnit } = require("../src/features/notice/units.ts");
const { statusLabel } = require("../src/features/notice/format.ts");
const { toVersions } = require("../src/features/notice/versions.ts");
const { trust } = require("../src/features/main/landing.ts");
const render = (component, props) => renderToStaticMarkup(React.createElement(component, props));
const summary = (props = {}) =>
  render(PersonalizationSummary, {
    kind: "homes",
    loading: false,
    error: false,
    eligible: 0,
    needsInput: 10,
    ...props,
  });
const blank = () => defaultDevice({ defaultPriorities: [] });

test("anonymous and saved-but-empty conditions never imply ineligibility", () => {
  snapshot = { status: "ready", device: null, session: null };
  assert.match(summary(), /조건을 입력하면/);
  assert.doesNotMatch(summary(), /0곳/);
  snapshot.device = blank();
  assert.match(summary(), /조건을 입력하면/);
  snapshot.device.head = "member";
  assert.match(summary(), /지원 가능/); // false인 householdHead도 실제 입력
  assert.match(summary(), /0곳/);
});
test("financial-only conditions are recognized with the actual criteria conversion", () => {
  snapshot = {
    status: "ready",
    device: blank(),
    session: { income: "", asset: "1000", assetUnknown: false, available: "", rankChecks: [] },
  };
  criteria = { assetCutsWon: [100_000_000], carCutsWon: [] };
  assert.match(summary(), /지원 가능/);
  criteria = undefined;
});
test("loading and request failures do not turn into zero eligible counts", () => {
  assert.match(summary({ loading: true }), /확인하고 있어요/);
  assert.doesNotMatch(summary({ loading: true }), /0곳/);
  assert.match(summary({ error: true }), /다시 시도/);
  assert.doesNotMatch(summary({ error: true }), /0곳/);
});
test("empty benefits give an anonymous user a returnable input route and a browse option", () => {
  snapshot = { status: "ready", device: null, session: null };
  const html = render(BenefitEmptyState, { filtered: false, onReset() {} });
  assert.match(html, /아직 조건을 입력하지 않았어요/);
  assert.match(html, /href="\/profile\?next=%2Fbenefits"/);
  assert.match(html, /href="\/homes"/);
  assert.doesNotMatch(html, /지금 받을 수 있는 혜택이 없어요/);
});
test("a category with no results offers reset without claiming every benefit is unavailable", () => {
  snapshot = { status: "ready", device: { ...blank(), head: "head" }, session: null };
  const html = render(BenefitEmptyState, { filtered: true, onReset() {} });
  assert.match(html, /전체 분야 보기/);
  assert.match(html, /모든 혜택의 신청 자격이 없다는 뜻은 아니에요/);
});
test("needs link to existing input steps; non-input requirements remain source checks", () => {
  assert.equal(inputHrefOf(["applicant.income"]), "/profile?step=2");
  assert.equal(inputHrefOf(["assets"]), "/profile?step=2");
  assert.equal(inputHrefOf(["applicant.marital"]), "/profile?step=2");
  assert.equal(inputHrefOf(["householdSize"]), "/profile?step=2");
  assert.equal(inputHrefOf(["homeOwner"]), "/profile?step=3");
  assert.equal(inputHrefOf(["subscription.months"]), "/profile?step=3");
  assert.equal(inputHrefOf(["welfareStatuses"]), "/profile?step=2");
  assert.equal(inputHrefOf(["birthDate"]), "/profile?step=1");
  assert.equal(inputHrefOf(["business.history"]), "/business/onboarding");
  assert.equal(inputHrefOf(["unavailable.input"]), undefined);
  for (const value of [null, "0", "4", "-1", "3<script>"]) assert.equal(profileStepOf(value), 1);
  assert.equal(profileStepOf("3"), 3);
});
test("input action returns to the public notice without copying URL queries or financial data", () => {
  const html = render(CheckAction, { inputHref: "/profile?step=3", web: true });
  assert.match(html, /\/profile\?step=3&amp;next=%2Fnotices%2Fpublic-notice/);
  const review = render(CheckAction, { web: true, onReview() {} });
  assert.match(review, /<button/);
  assert.match(review, /원문 확인/);
});
test("all-unknown eligibility is expanded and separates input repair from source review", () => {
  const html = render(EligibilityCard, {
    loading: false,
    error: false,
    variant: "web",
    onOpenOriginal() {},
    judgment: {
      verdict: "check",
      targets: [
        {
          id: "t",
          name: "일반",
          verdict: "check",
          counts: { met: 0, notMet: 0, unknown: 2 },
          items: [
            { id: "income", label: "소득", status: "unknown", inputHref: "/profile?step=3" },
            { id: "review", label: "원문 검수", status: "unknown", reason: "확인 중", page: 2 },
          ],
        },
      ],
    },
  });
  assert.match(html, /<details[^>]* open=""/);
  assert.match(html, /1개는 조건 입력으로/);
  assert.match(html, /개인정보를 더 입력해도 해결되지 않을 수/);
  assert.match(html, /원문 검수/);
});
test("documents keep conditional recipients and separate application from contract submission", () => {
  const items = [
    { id: "a", name: "등본", appliesTo: "신청자 전원", submissionTime: "신청 접수 시", desc: "" },
    {
      id: "b",
      name: "사업자등록증",
      appliesTo: "사업자인 경우",
      submissionTime: "신청 접수 시",
      desc: "",
    },
    {
      id: "c",
      name: "계약 도장",
      appliesTo: "현장 계약자",
      submissionTime: "현장 계약 시",
      desc: "",
    },
    { id: "d", name: "별도 서류", when: "해당자", desc: "" },
  ];
  assert.deepEqual(
    documentsBySubmission(items).map(([stage, docs]) => [stage, docs.length]),
    [
      ["신청 접수 시", 2],
      ["현장 계약 시", 1],
      ["제출 시점은 원문 확인", 1],
    ],
  );
  const html = render(DocumentChecklist, { items });
  assert.match(html, /제출 대상 · 사업자인 경우/);
  assert.match(html, /제출 시점 · 현장 계약 시/);
  assert.doesNotMatch(html, /모두 내요/);
});
test("listing fallback does not claim that an original with per-unit prices has no prices", () => {
  const item = {
    id: "id",
    title: "공고",
    provider: "SH",
    noticeType: null,
    regionCode: null,
    regionName: null,
    status: "UPCOMING",
    applyStart: "2026-11-16",
    applyEnd: "2026-11-19",
    dday: 2,
    overall: "NEEDS_INPUT",
    prepareCostWon: null,
    prepareCostNote: "PRICE_NOT_ANNOUNCED",
    areaScore: null,
    tags: [],
    siteCount: 1,
  };
  assert.match(toListing(item).prepNote, /상세에서 확인/);
  assert.doesNotMatch(toListing(item).prepNote, /공고에 금액이.*없/);
  assert.equal(toListing(item).due, statusLabel.UPCOMING);
  assert.equal(toListing({ ...item, status: "CLOSED", dday: -1 }).due, "접수 마감");
});
// 속초청초1은 같은 공급 그룹·주택형에 가군과 나군의 가격이 따로 있어요
const groupA = {
  houseType: "39.16",
  siteName: "속초청초1",
  supplyGroupId: "sg-t2-1-r3",
  exclusiveM2: 26.37,
  targetGroups: ["가군(생계·의료급여수급자 등)"],
  depositWon: 2_520_000,
  rentWon: 50_160,
  supplyCount: 100,
  evidence: [],
};
const groupB = {
  ...groupA,
  targetGroups: ["나군(일반 등)"],
  depositWon: 3_522_000,
  rentWon: 78_340,
  supplyCount: null,
};
function priceJudgment(prices, outcomes, hasUnits = false, source = prices) {
  const notice = toNotice({
    header: { id: "notice", title: "속초청초1 영구임대주택 예비입주자 모집", status: "APPLYING" },
    summary: { targetGroups: [], applicationChannels: [] },
    conditions: [],
    schedules: [],
    sites: [],
    areaSummaries: [],
    unitTypes: source,
    hasUnits,
    requiredDocuments: [],
    files: [],
  });
  const unitTypes = prices.map(({ houseType, supplyGroupId, targetGroups, depositWon }, i) => ({
    houseType,
    supplyGroupId,
    targetGroups,
    overall: outcomes[i],
    eligible: outcomes[i] === "ELIGIBLE",
    prepareCost: { depositWon, loan: null, prepareWon: depositWon, note: null },
  }));
  const judgment = toJudgment({ overall: "ELIGIBLE", targets: [], unitTypes }, notice, null);

  return { judgment, rows: withMine(notice.doc, judgment).housing.flatMap((h) => h.types) };
}

test("Sokcho 39.16 keeps each deposit with its own target and monthly rent", () => {
  const { judgment } = priceJudgment([groupA, groupB], ["ELIGIBLE", "ELIGIBLE"]);
  assert.equal(judgment.money.deposit, "252만 원");
  assert.match(judgment.money.type, /가군/);
  assert.equal(judgment.money.note, "월 임대료 5만 160원");
  const unit = {
    ...groupA,
    id: groupA.supplyGroupId,
    prices: [{ ...groupA, targets: groupA.targetGroups }],
  };
  assert.equal(toUnit(unit, [], judgment).prep, "252만 원");
  assert.equal(toUnit({ ...unit, id: "other" }, [], judgment).prep, "확인 필요");
  const changed = {
    ...unit,
    depositWon: 9_999,
    prices: [{ ...unit.prices[0], depositWon: 9_999 }],
  };
  assert.equal(toUnit(changed, [], judgment).prep, "확인 필요");
});

test("only the matching target is highlighted and used for personalized costs", () => {
  const { judgment, rows } = priceJudgment([groupA, groupB], ["INELIGIBLE", "ELIGIBLE"]);
  assert.deepEqual(
    rows.map((r) => r.mine),
    [false, true],
  );
  assert.match(judgment.money.type, /나군/);
  assert.equal(judgment.money.note, "월 임대료 7만 8,340원");
  const prices = [groupA, groupB].map((p) => ({ ...p, targets: p.targetGroups }));
  const unit = toUnit({ ...groupA, id: groupA.supplyGroupId, prices }, [], judgment);
  assert.equal(unit.ok, true);
  assert.equal(unit.depositWon, groupB.depositWon);
  assert.equal(unit.rent, "월 7만 8,340원");
  assert.deepEqual(
    unit.prices.map((p) => p.eligible),
    [false, true],
  );
  const equal = { ...groupB, depositWon: groupA.depositWon };
  const sameAmount = priceJudgment([groupA, equal], ["INELIGIBLE", "ELIGIBLE"]);
  assert.deepEqual(
    sameAmount.rows.map((r) => r.mine),
    [false, true],
  );
  assert.match(sameAmount.judgment.money.type, /나군/);
  assert.equal(sameAmount.judgment.money.note, "월 임대료 7만 8,340원");
});

test("ambiguous or stale targets never fall back to the cheapest price", () => {
  const { judgment, rows } = priceJudgment([groupA, groupB], ["INELIGIBLE", "NEEDS_INPUT"]);
  assert.equal(judgment.money, undefined);
  assert.equal(rows[1].checkTarget, true);
  assert.equal(
    rows.some((r) => r.mine),
    false,
  );
  const stale = priceJudgment([groupA], ["ELIGIBLE"], false, [groupB]);
  assert.equal(stale.judgment.money, undefined);
  const unknown = { ...groupA, rentWon: null };
  const missing = priceJudgment([unknown], ["ELIGIBLE"]);
  assert.equal(missing.judgment.money.note, "");
  const conflict = priceJudgment([groupA], ["ELIGIBLE"], false, [unknown, groupA]);
  assert.equal(conflict.judgment.money.note, "");
  const noPrice = priceJudgment([{ ...unknown, depositWon: null }], ["ELIGIBLE"]);
  assert.equal(noPrice.judgment.money.deposit, "원문 확인");
});

test("grouped units use the matching price row even when the cheapest rent belongs to another unit", () => {
  const other = { ...groupA, supplyGroupId: "other", depositWon: 3_000_000, rentWon: 40_000 };
  const { judgment, rows } = priceJudgment([groupA, other], ["ELIGIBLE", "NEEDS_INPUT"], true);
  assert.equal(judgment.money.note, "월 임대료 5만 160원");
  assert.equal(rows[0].mine, false);
  assert.equal(rows[0].checkTarget, true);
});

test("privacy explanation distinguishes temporary housing storage and exact-value loan transmission", () => {
  const text = trust[0].desc;
  assert.match(text, /탭에 임시 보관/);
  assert.match(text, /구간/);
  assert.match(text, /대출.*정확한 금액.*서버로 보내/);
  assert.doesNotMatch(text, /어디에도 저장하지 않/);
});

test("service receipt dates remain visible for one version and unchanged latest versions", () => {
  const first = {
    version: 1,
    kind: "NOTICE",
    reviewStatus: "APPROVED",
    changedFields: [],
    receivedAt: "2026-11-10T12:00:00",
  };
  assert.equal(toVersions([first]).length, 1);
  assert.equal(toVersions([first])[0].label, "서비스 첫 반영");
  assert.match(toVersions([first])[0].day, /2026년/);
  const rows = toVersions([
    first,
    { ...first, version: 2, receivedAt: "2026-11-11T12:00:00" },
    { ...first, version: 3, receivedAt: "2026-11-12T12:00:00" },
  ]);
  assert.deepEqual(
    rows.map((x) => x.version),
    [1, 3],
  );
  assert.match(rows[1].day, /11월 12일/);
  assert.equal(rows[1].label, "정보 다시 반영");
});

test("financial conditions show source exceptions alongside the default threshold", () => {
  const exemption = "수급자와 차상위계층은 소득·자산 검증 불필요(예비신혼부부 제외)";
  const relief = "기준일 이후 출산한 자녀 1인당 자산요건 10% 완화";
  const evidence = [`* ${exemption}`, `※ ${exemption}`, relief, "총자산가액 기준표"].map(
    (quote) => ({ quote, page: 4 }),
  );
  const response = {
    header: { id: "notice", title: "주거 공고", status: "APPLYING" },
    summary: { targetGroups: [], applicationChannels: [] },
    conditions: [
      { id: "assets", category: "ASSETS", description: "총자산 34,500만원 이하", evidence },
      { id: "other", category: "OTHER", description: "원문 확인", evidence },
    ],
    schedules: [],
    sites: [],
    areaSummaries: [],
    unitTypes: [],
    requiredDocuments: [],
    files: [],
  };
  const [assets, other] = toNotice(response).doc.eligibility;
  assert.equal(assets.text, "총자산 34,500만원 이하");
  assert.equal(assets.detail, `${exemption}\n${relief}`);
  assert.equal(other.detail, undefined);
});

test("혜택 판정 전후에 중복 수혜 제한과 선정 우선순위를 따로 표시한다", () => {
  const { toBenefitDetail } = require("../src/features/benefits/api.ts");
  const { BenefitNotes } = require("../src/features/benefits/components/BenefitNotes.tsx");
  const priority = "65세 이상 고령·주택 노후도 순으로 우선 지원";
  const overlap = "유사한 지원을 받는 경우 중복 지원하지 않음";
  const detail = {
    header: { title: "태백시 주거취약계층 주거환경개선 지원사업", category: "HOUSING" },
    supports: [],
    documents: [],
    sources: [],
    conditions: [
      { type: "PRIORITY", rawText: priority },
      { type: "EXCLUSIVE", rawText: overlap },
    ],
  };
  const evaluation = { overall: "NEEDS_INPUT", conditions: [], notes: [priority, overlap] };
  for (const result of [undefined, evaluation]) {
    const benefit = toBenefitDetail(detail, result);
    assert.equal(benefit.overlap, overlap);
    assert.equal(benefit.priority, priority);
    assert.deepEqual(benefit.elig, []);
    const html = render(BenefitNotes, benefit);
    assert.match(html, /함께 못 받는 혜택<\/dt><dd[^>]*>유사한 지원/);
    assert.match(html, /선정 우선순위<\/dt><dd[^>]*>65세 이상/);
  }

  const onlyPriority = toBenefitDetail(
    { ...detail, conditions: [detail.conditions[0]] },
    { ...evaluation, notes: [priority] },
  );
  const html = render(BenefitNotes, onlyPriority);
  assert.match(html, /선정 우선순위/);
  assert.doesNotMatch(html, /함께 못 받는 혜택/);
  assert.equal(render(BenefitNotes, toBenefitDetail({ ...detail, conditions: [] })), "");
});

const { QueryClient, QueryObserver, MutationObserver } = require("@tanstack/react-query");
const { refreshAfterWrite, storeAfterWrite } = require("../src/shared/lib/queryWrites");
const { favoriteWrite, overlayFavorites } = require("../src/features/favorites/writes");

function delayedRead(t, queryKey) {
  const client = new QueryClient();
  const first = Promise.withResolvers();
  let reads = 0;
  const options = {
    queryKey,
    staleTime: 60000,
    queryFn: async () => {
      reads += 1;

      return reads === 1 ? first.promise : 8;
    },
  };
  const observer = new QueryObserver(client, options);
  const unsubscribe = observer.subscribe(() => {});
  t.after(() => {
    unsubscribe();
    client.clear();
  });
  assert.equal(reads, 1);

  return {
    client,
    finish: async () => {
      first.resolve(7);
      await new Promise((resolve) => setImmediate(resolve));
      assert.equal(client.getQueryData(queryKey), 8);
      assert.equal(await client.fetchQuery(options), 8);

      return reads;
    },
  };
}

for (const key of [
  ["favorites"],
  ["preparations", "me"],
  ["alerts", "unread"],
  ["admin", "live", "counts"],
]) {
  test("저장 전에 시작된 최초 조회가 새 값을 덮어쓰지 않는다 " + key.join("/"), async (t) => {
    const { client, finish } = delayedRead(t, key);
    await refreshAfterWrite(client, key.slice(0, 1));

    assert.equal(await finish(), 2);
  });
}

test("저장 응답을 받으면 과거 개인정보 조회를 취소하고 다른 계정 캐시를 보존한다", async (t) => {
  const key = ["me", "email-notifications", "A"];
  const other = ["me", "email-notifications", "B"];
  const { client, finish } = delayedRead(t, key);
  client.setQueryData(other, 3);
  await storeAfterWrite(client, key, 8);

  assert.equal(await finish(), 1);
  assert.equal(client.getQueryData(other), 3);
});

test("관심 공고 한 건의 실패가 동시에 성공한 다른 항목을 되돌리지 않는다", async (t) => {
  const client = new QueryClient();
  t.after(() => client.clear());
  const key = ["favorites"];
  const a = { targetType: "NOTICE", targetId: "a" };
  const b = { targetType: "NOTICE", targetId: "b" };
  const remove = { item: a, remove: true };
  const add = { item: b, remove: false };
  const slow = Promise.withResolvers();
  const started = Promise.withResolvers();
  client.setQueryData(key, [a]);
  const first = new MutationObserver(
    client,
    favoriteWrite(client, key, () => {
      started.resolve();

      return slow.promise;
    }),
  );
  const second = new MutationObserver(
    client,
    favoriteWrite(client, key, async () => {}),
  );
  const failed = assert.rejects(first.mutate(remove), /failed/);
  await started.promise;
  await second.mutate(add);
  assert.deepEqual(overlayFavorites(client.getQueryData(key), [remove, add]), [b]);
  slow.reject(new Error("failed"));
  await failed;

  assert.deepEqual(client.getQueryData(key), [b, a]);
});
