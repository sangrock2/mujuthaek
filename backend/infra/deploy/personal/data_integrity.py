"""운영 호스트에서 수집·검수·공개 기록을 읽기 전용으로 대조한다."""

import argparse
import json
import subprocess
import sys
from collections import defaultdict
from datetime import datetime, timezone

POSTGRES = "mujuthaek-personal-postgres-1"

# 원문, 메일, 회원 정보는 내보내지 않는다. 각 DB에서 비교에 필요한 키와 상태만 읽는다.
COLLECTOR = """
select json_build_array(id, latest_version, deadline_on, parent_post_id)
from raw_posts
where latest_version > 0 and kind in ('NOTICE', 'CORRECTION')
"""

EXTRACTION = """
select json_build_object('job', j.id, 'event', j.completed_event_id, 'decision', r.status,
  'raw', j.raw_post_id, 'version', j.raw_version,
  'parent', j.raw_event #>> '{payload,supersedesPostId}',
  'stale_hold', exists (
      select 1 from publication_holds h where h.job_id = j.id and
        (h.released_at is null and to_jsonb(h)->>'cancelled_at' is null and r.status <> 'PENDING'
         or r.status = 'REJECTED' and h.released_at > r.decided_at)))
from extraction_jobs j join review_queue r on r.job_id = j.id
where j.field in ('HOUSING','BUSINESS_SPACE')
  and coalesce(r.decided_at, j.updated_at) < now() - interval '15 minutes'
  and (r.status <> 'PENDING' or j.raw_event #>> '{payload,kind}' = 'CORRECTION')
"""

EVENTS = """
select json_build_array(event_id, outcome, raw_post_id, raw_version)
from notice.extraction_results where review_status='APPROVED'
"""

NOTICES = """
select json_build_object(
  'id', n.id, 'into', n.merged_into, 'hidden', n.hidden, 'version', v.version,
  'raw', v.raw_post_id, 'raw_version', v.raw_version,
  'end', n.apply_end, 'closed', n.source_closed_on, 'status', n.status,
  'end_on', v.payload #>> '{schedule,applyEndOn}',
  'start_on', v.payload #>> '{schedule,applyStartOn}',
  'windows', array(select w->>'applyEndOn' from jsonb_array_elements(v.application_windows) w),
  'applications', (select count(*) from jsonb_array_elements(v.payload #> '{notice,schedules}') s
                   where s->'kinds' ? 'APPLICATION'),
  'detached', not exists (select 1 from notice.notice_posts p where p.notice_id=n.id and p.raw_post_id=v.raw_post_id),
  'missing_location', n.merged_into is null and not n.hidden and n.field = 'HOUSING'
    and j.notice_id is null
    and not exists (select 1 from area.notice_locations l where l.notice_id=n.id and l.notice_version=v.version)
    and exists (select 1 from jsonb_array_elements(v.payload #> '{notice,locations}') with ordinality as e(l,i)
                where coalesce(l->>'kind','') <> 'AREA' and nullif(l->>'id','') is not null
                  and nullif(trim(l->>'address'),'') is not null
                  and not exists (select 1 from jsonb_array_elements(v.held_items) h
                      where h->>'target' in ('', '/locations', '/locations/' || (i-1))
                         or h->>'target' like '/locations/' || (i-1) || '/%')),
  'location_failed', j.finished_at is null and j.failures >= 5,
  'invalid_pair', exists (select 1 from notice.notice_duplicate_candidates d
      where d.status in ('REJECTED','UNMERGED') and
        ((d.notice_id=n.id and d.candidate_of=n.merged_into)
         or (d.candidate_of=n.id and d.notice_id=n.merged_into))),
  'pdf', case when n.merged_into is not null or exists (
    select 1 from notice.notices child where child.merged_into=n.id)
    then array(select distinct lower(d->>'sha256') from jsonb_array_elements(v.payload #> '{notice,documents}') d
               where d->>'kind'='PDF' and d->>'sha256' ~ '^[0-9a-fA-F]{64}$') end)
from notice.notices n
left join notice.notice_versions v on v.notice_id=n.id and v.version=n.current_version
left join area.notice_location_jobs j on j.notice_id=n.id and j.notice_version=n.current_version
where n.current_version>0 or n.merged_into is not null
"""


def read(database, query, container):
    command = [
        "docker", "exec", "-i", "-e",
        "PGOPTIONS=-c default_transaction_read_only=on -c statement_timeout=20000 -c lock_timeout=2000",
        container, "psql", "-X", "-qAt", "-v", "ON_ERROR_STOP=1", "-U", "postgres", "-d", database,
    ]
    result = subprocess.run(
        command, input="BEGIN READ ONLY;\n" + query + ";\nCOMMIT;\n",
        capture_output=True, encoding="utf-8", check=True, timeout=30,
    )
    return [json.loads(line) for line in result.stdout.splitlines() if line.strip()]


def expected_end(row):
    # CompletedNotice.applyPeriod와 동일하게 복수 접수 일정이 모두 확인될 때만 가장 늦은 날짜를 쓴다.
    if row["closed"]:
        return row["closed"]
    windows = row["windows"]
    if not windows or (row["applications"] <= 1 and (row["start_on"] or row["end_on"])):
        return row["end_on"]
    if len(windows) < row["applications"] or not all(windows):
        return None
    return max(windows)


def inspect(raw, jobs, events, notices):
    sources = {key: (version, deadline, parent) for key, version, deadline, parent in raw}
    results = {key: (outcome, post, version) for key, outcome, post, version in events}
    indexed = {row["id"]: row for row in notices}
    issues = defaultdict(set)
    for job in jobs:
        if job["stale_hold"]:
            issues["decided_hold"].add(job["job"])
        if job["decision"] == "APPROVED":
            result = results.get(job["event"])
            if not result or result[0] in ("HELD", "UNSUPPORTED_FIELD") or result[1:] != (job["raw"], job["version"]):
                issues["approval_not_applied"].add(job["job"])
        if job["decision"] == "PENDING" and job["raw"] in sources:
            version, _, parent = sources[job["raw"]]
            if version == job["version"] and parent and parent != job["parent"]:
                issues["correction_parent"].add(job["job"])

    for key, row in indexed.items():
        if not row["version"]:
            issues["missing_version"].add(key)
            continue
        if row["into"]:
            head = indexed.get(row["into"])
            if not head or head["hidden"] or head["into"] or row["hidden"] or row["invalid_pair"]:
                issues["invalid_merge"].add(key)
            elif not row["pdf"] or set(row["pdf"]) != set(head["pdf"] or []):
                # 대표 공고가 정정된 경우에도 다를 수 있어 확인 대상으로만 분류한다.
                issues["merge_document_review"].add(key)
            continue
        if row["hidden"]:
            continue
        if row["detached"]:
            issues["unlinked_source"].add(key)
        if row["missing_location"]:
            issues["missing_location"].add(key)
        if row["location_failed"]:
            issues["failed_location"].add(key)
        if row["end"] != expected_end(row):
            issues["published_deadline"].add(key)
        if row["closed"] and row["status"] != "CLOSED":
            issues["closure_status"].add(key)
        source = sources.get(row["raw"])
        if not source or source[0] < row["raw_version"]:
            issues["missing_source"].add(key)
        elif not row["closed"] and source[0] == row["raw_version"] and source[1] and source[1] != row["end"]:
            issues["agency_deadline_review"].add(key)

    return {
        "counts": {"sources": len(raw), "reviews": len(jobs), "api_approvals": len(events), "notices": len(notices)},
        "issues": {name: {"count": len(ids), "sample_ids": sorted(ids)[:10]} for name, ids in sorted(issues.items())},
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--container", default=POSTGRES)
    args = parser.parse_args()
    try:
        result = inspect(
            read("collector", COLLECTOR, args.container),
            read("extraction", EXTRACTION, args.container),
            read("api", EVENTS, args.container),
            read("api", NOTICES, args.container),
        )
    except (OSError, subprocess.SubprocessError, ValueError, KeyError, TypeError) as exc:
        print(json.dumps({"status": "ERROR", "error": type(exc).__name__}), file=sys.stderr)
        return 2
    empty = not result["counts"]["notices"] or not result["counts"]["sources"]
    result["status"] = "EMPTY" if empty else "REVIEW" if result["issues"] else "OK"
    result["checked_at"] = datetime.now(timezone.utc).isoformat()
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 2 if empty else int(bool(result["issues"]))


if __name__ == "__main__":
    raise SystemExit(main())
