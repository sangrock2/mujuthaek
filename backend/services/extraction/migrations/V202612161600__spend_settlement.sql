-- 기존 장부의 정산 근거는 소급해서 확정하지 않는다.
alter table extraction_spend add column settlement_kind text
    check (settlement_kind in ('USAGE', 'UNCERTAIN'));
create index extraction_spend_job_idx on extraction_spend (job_id) where job_id is not null;
