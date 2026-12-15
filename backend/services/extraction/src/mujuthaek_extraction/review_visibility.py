"""관리자 대기열의 목록과 건수에 공통으로 쓰는 조회 조건. 상태와 발행 기록은 바꾸지 않습니다."""

# 같은 원본의 상위 버전이 발행되었거나 검수 가능한 후보로 대기 중인 경우만 비교합니다.
# 원본 자료 오류·처리 실패로 새 후보가 없으면 이전 버전을 유지합니다.
CURRENT_NOTICE = """
    (r.reasons ? 'USER_REPORT' or not exists (
        select 1 from extraction_jobs newer
        where newer.raw_post_id = j.raw_post_id and newer.raw_version > j.raw_version
          and (newer.completed_event_id is not null or (
              newer.status = 'IN_REVIEW' and newer.candidate is not null
              and exists (select 1 from review_queue q where q.job_id = newer.id and q.status = 'PENDING')
          ))
    ))
"""

# 정정·후속 게시물은 수집기가 원공고를 가리킵니다. 연결이 없는 작업은 원본 ID로, 원본도 없으면 작업 ID로 구분합니다.
REVIEW_GROUP_ID = """
    coalesce(case when j.raw_event->'payload'->>'kind' in ('CORRECTION', 'FOLLOW_UP')
        and j.raw_event->'payload'->>'supersedesPostId' ~* '^[0-9a-f]{8}(-[0-9a-f]{4}){3}-[0-9a-f]{12}$'
        then (j.raw_event->'payload'->>'supersedesPostId')::uuid end, j.raw_post_id, j.id)
"""

_TODAY = "(now() at time zone 'Asia/Seoul')::date"


def _day(value: str) -> str:
    """잘못된 날짜가 대기열 조회를 막지 않게 PostgreSQL에서 형 변환 전에 검사합니다."""
    return f"""case when {value} ~ '^[0-9]{{4}}-[0-9]{{2}}-[0-9]{{2}}$' and pg_input_is_valid({value}, 'date')
                   then ({value})::date end"""


def _schedule_day(key: str) -> str:
    value = f"s->'{key}'->>'value'"
    return f"""case s->'{key}'->>'precision'
        when 'DAY' then {_day(value)}
        when 'MINUTE' then case when {value} ~ '^[0-9]{{4}}-[0-9]{{2}}-[0-9]{{2}}T.*(Z|[+-][0-9]{{2}}:[0-9]{{2}})$'
            and pg_input_is_valid({value}, 'timestamptz') then (({value})::timestamptz at time zone 'Asia/Seoul')::date end
        end"""


# 공개본이 마감돼도 정정·후속 문서의 별도 일정이 남아 있거나 제보가 있으면 묶음 전체를 보여 줍니다.
ACTIVE_REVIEW_GROUPS = f"""
    with published_states as (select %s::jsonb states),
    pending_windows as (
        select j.id, {REVIEW_GROUP_ID} group_id, j.field, j.raw_event->'payload'->>'kind' kind,
               (p.states->>({REVIEW_GROUP_ID})::text)::boolean root_closed,
               (p.states->>j.raw_post_id::text)::boolean published_closed,
               r.reasons ? 'USER_REPORT' reported,
               exists (
                   select 1 from jsonb_array_elements(nullif(j.candidate->'schedules', 'null')) s
                   where {_schedule_day("endsAt")} >= {_TODAY} or {_schedule_day("startsAt")} >= {_TODAY}
               ) has_live_schedule,
               (select bool_and(coalesce(
                    s->>'endStatus' = 'FIXED' and s->>'endCondition' is null
                    and {_schedule_day("endsAt")} < {_TODAY}
                    and (s->>'startsAt' is null or {_schedule_day("startsAt")} <= {_schedule_day("endsAt")})
                    and not (coalesce(j.candidate#>>'{{quality,coverage,schedules,status}}', 'EXTRACTED') <> 'EXTRACTED'
                     or exists (
                         select 1 from jsonb_array_elements(
                             coalesce(j.candidate->'quality'->'heldItems', '[]')
                             || coalesce(j.candidate->'quality'->'reviewIssues', '[]')
                         ) h where h->>'target' ~ '^/(schedules|quality/coverage/schedules)(/|$)'
                     )), false))
                from jsonb_array_elements(nullif(j.candidate->'schedules', 'null')) s
                where jsonb_exists(s->'kinds', 'APPLICATION')) ended
        from review_queue r join extraction_jobs j on j.id = r.job_id cross join published_states p
        where r.status = 'PENDING' and {CURRENT_NOTICE}
    ), review_window_state as (
        select group_id, bool_and(field is not distinct from 'HOUSING') housing,
               coalesce(bool_and(root_closed), bool_and(published_closed)) closed,
               bool_or(reported or (kind in ('CORRECTION', 'FOLLOW_UP') and has_live_schedule)) needs_review,
               bool_and(coalesce(ended, false)) filter (where kind in ('NOTICE', 'CORRECTION')) all_ended,
               bool_or(not ended) filter (where kind in ('NOTICE', 'CORRECTION')) possible_new_window
        from pending_windows group by group_id
    ), archived_groups as (
        select group_id from review_window_state
        where housing and not coalesce(needs_review, false) and case closed
            when true then not coalesce(possible_new_window, false)
            when false then false
            else coalesce(all_ended, false)
        end
    )
"""

# 신고 담당자가 생략된 재검수도 신고 사유를 기준으로 분류합니다.
REPORTED_BENEFIT = "(v.opened_by is not null or v.reasons ? 'REPORTED')"
ACTIVE_BENEFIT = f"""
    ({REPORTED_BENEFIT} or (
        not exists (select 1 from benefit_results newer
                    where newer.raw_policy_id = v.raw_policy_id and newer.raw_version > v.raw_version)
        and not coalesce(
            {_day("r.list_apply_end")} < {_TODAY}
            and r.payload->'schedule'->'applyAlways' = 'false'::jsonb
            and (r.payload->'schedule'->>'applyStart' is null
                 or {_day("r.payload->'schedule'->>'applyStart'")} <= {_day("r.list_apply_end")})
            and coalesce(r.payload->'schedule'->>'rawText', '') !~ '상시|수시|연중|소진|선착순|미정|추후|연장|매월|매년|분기별',
            false)
    ))
"""
