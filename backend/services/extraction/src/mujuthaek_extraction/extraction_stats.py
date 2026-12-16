"""한국 시간 기준 추출 시도·사용량 비용 및 원본 버전별 최종 상태. 상세 기록은 별도로 집계한다."""

from __future__ import annotations

import logging
from collections import Counter, OrderedDict, defaultdict
from collections.abc import Iterable
from datetime import date, timedelta
from threading import Lock, Thread
from time import monotonic
from typing import Any

from mujuthaek_extraction.model.credit import BILLING_LIMIT_CODES
from mujuthaek_extraction.trace_view import trace_view

MAX_DAYS = 90
MAX_USAGE_JOBS = 3000  # 작업 기록(usage)을 풀어 볼 최대 작업 수. 넘으면 최근 것만 보고 truncated
TOP_JOBS = 10

AUTO, PARTIAL, REVIEW, FAILED, OTHER = "AUTO", "PARTIAL", "REVIEW", "FAILED", "OTHER"
GROUP_LABELS = {
    AUTO: "자동 통과",
    PARTIAL: "부분 통과",
    REVIEW: "검수 대기",
    "APPROVED": "승인",
    FAILED: "실패",
    "WAITING_SOURCE": "원문 대기",
    "INTERRUPTED": "중단",
    "REJECTED": "반려·거절",
    "SUPERSEDED": "대체됨",
    OTHER: "기타",
}
STATUS_GROUP = {**{k: k for k in GROUP_LABELS}, "COMPLETED": AUTO, "IN_REVIEW": REVIEW, "INTAKE_REVIEW": REVIEW}

CALL_LIMIT, BUDGET, OUTPUT_LIMIT, ERROR = "CALL_LIMIT", "BUDGET", "OUTPUT_LIMIT", "ERROR"
STOP_LABELS = {CALL_LIMIT: "호출 상한", BUDGET: "예산 상한", OUTPUT_LIMIT: "출력 한도", ERROR: "오류"}


def status_group(status: str | None) -> str:
    return STATUS_GROUP.get(status or "", OTHER)


def stop_kind(reason: str) -> str:
    """멈춘 이유 글(v2/agents/section.py) → 종류. 「모델 호출 상한(N번)」, 「…공고 예산 상한($x)에 닿아…」(BudgetExceeded),
    「출력 한도(N토큰)에서 잘림」, 그 밖은 모델·연결 오류(「APITimeoutError: …」)."""
    if "호출 상한" in reason:
        return CALL_LIMIT
    if "예산 상한" in reason or reason.startswith("BudgetExceeded"):
        return BUDGET
    if "출력 한도" in reason:
        return OUTPUT_LIMIT
    return ERROR


def statuses(rows: Iterable[tuple[str | None, int]]) -> dict[str, Any]:
    raw: dict[str, int] = {}
    groups = {g: {"group": g, "label": label, "notices": 0} for g, label in GROUP_LABELS.items()}
    for status, notices in rows:
        raw[status or "UNKNOWN"] = raw.get(status or "UNKNOWN", 0) + int(notices)
        groups[status_group(status)]["notices"] += int(notices)
    total = sum(raw.values())
    for g in groups.values():
        g["ratio"] = round(g["notices"] / total, 4) if total else None
    published = groups[AUTO]["notices"] + groups[PARTIAL]["notices"]
    return {
        "groups": list(groups.values()),
        "byStatus": dict(sorted(raw.items(), key=lambda kv: -kv[1])),
        "publishedWithoutReview": published,
        "publishedWithoutReviewRatio": round(published / total, 4) if total else None,
    }


def usage_stats(usages: Iterable[Any]) -> dict[str, Any]:
    """작업 기록(usage) 여러 개 → 담당별 비용 비중·캐시 비율·멈춤·넣기 거절·해결 담당 채택. 작업마다 trace_view로 줄인 뒤 더합니다."""
    jobs = v2_jobs = jobs_with_stops = 0
    input_tokens = cached_tokens = output_tokens = 0
    cost = 0.0
    agents: dict[str, dict[str, Any]] = {}
    stops = dict.fromkeys(STOP_LABELS, 0)
    stops_by_agent: dict[str, dict[str, Any]] = {}
    add_rejections = rejected_left = 0
    resolver = {"agents": 0, "adopted": 0, "conversations": 0}
    for usage in usages:
        view = trace_view(usage if isinstance(usage, dict) else None, include_sources=False)
        jobs += 1
        v2_jobs += view["engine"] == "V2"
        totals = view["totals"]
        input_tokens += totals["inputTokens"]
        cached_tokens += totals["cachedTokens"]
        output_tokens += totals["outputTokens"]
        cost += totals["costUsd"]
        if view["v1Calls"]["calls"]:
            _add_agent(agents, "v1", "V1 방식 호출(그림 판독·재확인 등)", view["v1Calls"]["calls"], view["v1Calls"]["costUsd"])
        for a in view["byAgent"]:
            _add_agent(agents, a["agent"], a["label"], a["calls"], a["costUsd"])
        jobs_with_stops += bool(view["stopped"])
        for s in view["stopped"]:
            stops[stop_kind(s["reason"])] += 1
            entry = stops_by_agent.setdefault(str(s["agent"] or ""), {"agent": s["agent"], "label": s["label"], "count": 0})
            entry["count"] += 1
        for agent in view["agents"]:
            add_rejections += _add_rejections(agent)
            rejected_left += len(agent["rejected"])
            run = agent.get("resolver")
            if run and run.get("runs"):
                resolver["agents"] += 1
                resolver["adopted"] += bool(run.get("adopted"))
                resolver["conversations"] += int(run.get("runs") or 0)
    by_agent = sorted(agents.values(), key=lambda a: -a["costUsd"])
    for a in by_agent:
        a["share"] = round(a["costUsd"] / cost, 4) if cost else None
        a["costUsd"] = round(a["costUsd"], 6)
    return {
        "jobs": jobs,
        "v2Jobs": v2_jobs,
        "costUsd": round(cost, 6),
        "inputTokens": input_tokens,
        "cachedTokens": cached_tokens,
        "outputTokens": output_tokens,
        "cachedRatio": round(cached_tokens / input_tokens, 4) if input_tokens else None,
        "byAgent": by_agent,
        "stops": {
            "total": sum(stops.values()),
            "jobs": jobs_with_stops,
            "byKind": [{"kind": k, "label": STOP_LABELS[k], "count": n} for k, n in stops.items()],
            "byAgent": sorted(stops_by_agent.values(), key=lambda s: -s["count"]),
        },
        "addRejections": add_rejections,
        "rejectedLeft": rejected_left,
        "resolver": resolver,
    }


def _add_agent(agents: dict[str, dict[str, Any]], key: str, label: str, calls: int, cost: float) -> None:
    a = agents.setdefault(key, {"agent": key, "label": label, "calls": 0, "costUsd": 0.0})
    a["calls"] += calls
    a["costUsd"] += cost


def _add_rejections(agent: dict[str, Any]) -> int:
    """담당 하나의 대화(기준표 담당·해결 담당 대화 포함)에서 넣기(add_…) 결과가 거절·오류인 횟수."""
    turn_lists = [agent["turns"], *(t["turns"] for t in agent.get("tables") or [])]
    turn_lists += [c["turns"] for c in (agent.get("resolver") or {}).get("conversations") or []]
    return sum(1 for turns in turn_lists for turn in turns for r in turn["results"] if r["failed"] and str(r["name"] or "").startswith("add_"))


# ---- DB 읽기 (store.JobStore.extraction_stats가 부름) ----
# 기간 시작: 한국 시간 오늘 0시에서 days-1일 전
_SINCE = "(date_trunc('day', now() at time zone 'Asia/Seoul') - make_interval(days => %(days)s - 1)) at time zone 'Asia/Seoul'"
# 기간 안의 각 시도는 한 번만 센다. 사용량 응답이 없던 호출은 예산에만 들어간다.
_JOBS_SQL = f"""
with ledger as (
    select s.job_id,
        sum(s.cost_usd) filter (where s.settlement_kind = 'USAGE') as confirmed,
        sum(s.cost_usd) filter (where s.settlement_kind is null and s.cost_usd <> s.reserved_usd) as inferred,
        sum(s.reserved_usd) filter (
            where s.settlement_kind = 'UNCERTAIN' or s.cost_usd is null or
                (s.settlement_kind is null and s.cost_usd = s.reserved_usd)
        ) as uncertain
    from extraction_spend s join extraction_jobs j on s.job_id = j.id
    where j.created_at >= {_SINCE}
    group by s.job_id
)
select j.id, case when j.status in ('IN_REVIEW', 'INTAKE_REVIEW') and r.status in ('REJECTED','SUPERSEDED')
                  then r.status else j.status end,
       j.created_at, to_char(j.created_at at time zone 'Asia/Seoul', 'YYYY-MM-DD'),
       coalesce(j.list_title, j.list_source_title), j.source_code, j.raw_post_id, j.raw_version,
       coalesce(l.confirmed,0), coalesce(l.inferred,0), coalesce(l.uncertain,0),
       case when l.job_id is null then coalesce(j.cost_usd,0) else 0 end,
       j.error ~* '({"|".join(sorted(BILLING_LIMIT_CODES))})'
from extraction_jobs j left join ledger l on l.job_id = j.id left join review_queue r on r.job_id = j.id
where j.created_at >= {_SINCE} order by j.created_at desc, j.id desc
"""
_USAGE_SQL = "select usage from extraction_jobs where id = any(%s::uuid[])"
_PERIOD_SQL = f"select to_char(({_SINCE}) at time zone 'Asia/Seoul', 'YYYY-MM-DD'), to_char(now() at time zone 'Asia/Seoul', 'YYYY-MM-DD')"


def collect(conn, days: int) -> dict[str, Any]:
    params = {"days": days}
    since, today = conn.execute(_PERIOD_SQL, params).fetchone()
    rows = conn.execute(_JOBS_SQL, params).fetchall()
    return assemble(days, since, today, rows)


def collect_usage(conn, job_ids: tuple[str, ...]) -> dict[str, Any]:
    with conn.transaction(), conn.cursor(name="extraction_stats_usage") as cur:
        cur.itersize = 20
        cur.execute(_USAGE_SQL, (list(job_ids),))
        return usage_stats(row[0] for row in cur)


def _breakdown() -> dict[str, Any]:
    return dict(jobs=0, usageEstimateUsd=0, confirmedUsd=0, inferredUsd=0, reservationMatchUsd=0, creditLimitMatchUsd=0, unclassifiedUsd=0)


def assemble(days: int, since: str, today: str, rows: list[tuple[Any, ...]]) -> dict[str, Any]:
    """공고 상태는 최신 작업 기준, 비용과 실패 횟수는 각 시도 기준이다. 금액은 장부 정밀도로 합산한다."""
    latest: dict[tuple, str] = {}
    per_notice: Counter = Counter()
    daily_notices: dict[str, set] = defaultdict(set)
    daily_cost: Counter = Counter()
    daily_jobs: Counter = Counter()
    attempts = {g: _breakdown() for g in GROUP_LABELS}
    total = _breakdown()
    ranked = []
    for job, status, created, day, title, source, raw_id, version, confirmed, inferred, unknown, unmatched, credit in rows:
        notice = (raw_id, version) if raw_id else (job,)
        latest.setdefault(notice, status)
        cost = confirmed + inferred
        per_notice[notice] += cost
        daily_cost[day] += cost
        daily_jobs[day] += 1
        daily_notices[day].add(notice)
        group = status_group(status)
        for item in (total, attempts[group]):
            item["jobs"] += 1
            item["usageEstimateUsd"] += cost
            item["confirmedUsd"] += confirmed
            item["inferredUsd"] += inferred
            item["reservationMatchUsd"] += unknown
            item["creditLimitMatchUsd"] += unknown if credit else 0
            item["unclassifiedUsd"] += unmatched
        if cost > 0:
            ranked.append(
                dict(
                    jobId=str(job),
                    status=status,
                    statusGroup=group,
                    costUsd=float(cost),
                    createdAt=created.isoformat(),
                    title=title,
                    sourceCode=source,
                    rawPostId=str(raw_id) if raw_id else None,
                    rawVersion=version,
                )
            )

    notices = len(latest)
    dates = [(date.fromisoformat(since) + timedelta(days=n)).isoformat() for n in range(days)]
    for item in (total, *attempts.values()):
        for key in item:
            if key.endswith("Usd"):
                item[key] = round(float(item[key]), 6)
    final = statuses(Counter(latest.values()).items())
    for group in final["groups"]:
        attempt = attempts[group["group"]]
        group.update(jobs=attempt["jobs"], costUsd=attempt["usageEstimateUsd"])
    cost = total["usageEstimateUsd"]
    return {
        "days": days,
        "since": since,
        "until": today,
        "jobs": len(rows),
        "notices": notices,
        "costBasis": "USAGE_BY_ATTEMPT",
        "costUsd": cost,
        "costBreakdown": {"all": total, "failed": attempts[FAILED]},
        "costPerNotice": {
            "avgUsd": round(cost / notices, 6) if notices else None,
            "maxUsd": round(float(max(per_notice.values())), 6) if notices else None,
        },
        "statuses": final,
        "daily": [dict(date=d, jobs=daily_jobs[d], notices=len(daily_notices[d]), costUsd=round(float(daily_cost[d]), 6)) for d in dates],
        "topJobs": sorted(ranked, key=lambda j: -j["costUsd"])[:TOP_JOBS],
        "_usageIds": tuple(str(row[0]) for row in rows[:MAX_USAGE_JOBS]),
    }


class UsageCache:
    """상세 추적은 요청 밖에서 한 번만 읽는다. 동일한 작업 목록의 결과만 재사용한다."""

    def __init__(self, store_session):
        self.session = store_session
        self.lock = Lock()
        self.running = False
        self.results: OrderedDict = OrderedDict()

    def get(self, ids: tuple[str, ...], jobs: int) -> dict[str, Any]:
        metadata = {"limit": MAX_USAGE_JOBS, "truncated": jobs > len(ids)}
        if not ids:
            return {**usage_stats([]), **metadata, "state": "ready"}
        with self.lock:
            cached = self.results.get(ids)
            if cached and cached[0] > monotonic():
                self.results.move_to_end(ids)
                return {**cached[1], **metadata}
            if not self.running:
                self.running = True
                Thread(target=self._read, args=(ids,), daemon=True, name="extraction-usage").start()
        return {**usage_stats([]), **metadata, "state": "pending"}

    def _read(self, ids: tuple[str, ...]) -> None:
        try:
            with self.session() as store:
                result = store.extraction_usage(ids)
            result = {**result, "state": "ready"}
            ttl = 300
        except Exception:
            logging.getLogger(__name__).exception("추출 상세 통계 조회 실패")
            result = {**usage_stats([]), "state": "error"}
            ttl = 5
        with self.lock:
            self.running = False
            self.results[ids] = (monotonic() + ttl, result)
            self.results.move_to_end(ids)
            while len(self.results) > 6:
                self.results.popitem(last=False)
