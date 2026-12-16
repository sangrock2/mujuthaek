-- 검수로 종결된 자동 결과는 실제 발행 시각과 구분해 보존한다.
alter table publication_holds add column cancelled_at timestamptz;
alter table publication_holds add constraint publication_holds_terminal_state
    check (released_at is null or cancelled_at is null);
update publication_holds h set cancelled_at = now()
where h.released_at is null and (
    exists (select 1 from review_queue r where r.job_id = h.job_id and r.status <> 'PENDING')
    or exists (
        select 1 from benefit_results b join benefit_reviews r on r.result_id = b.id
        where b.event_id = h.event_id and r.status <> 'PENDING'
    )
);
drop index publication_holds_pending;
create index publication_holds_pending on publication_holds (created_at, event_id)
    where released_at is null and cancelled_at is null;
create index publication_holds_job on publication_holds (job_id)
    where released_at is null and cancelled_at is null;
