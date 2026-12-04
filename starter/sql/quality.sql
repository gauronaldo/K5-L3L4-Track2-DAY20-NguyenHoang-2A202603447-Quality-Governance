-- Q01
-- Accuracy theo khóa (order_id, source_seq): thiếu dòng ledger hoặc số tiền khác ledger đều là vi phạm.
SELECT DISTINCT e.unit_id FROM scope e
LEFT JOIN ledger l USING (order_id, source_seq)
WHERE l.order_id IS NULL
   OR e.amount_vnd IS NULL
   OR e.amount_vnd IS DISTINCT FROM l.amount_vnd
-- Q02
-- Consistency tại cùng cutoff: thiếu dòng snapshot hoặc status khác snapshot.
SELECT DISTINCT e.unit_id FROM scope e
LEFT JOIN status_snapshot s USING (order_id, cutoff_utc)
WHERE s.order_id IS NULL
   OR e.status IS DISTINCT FROM s.status
-- Q03
-- Completeness: customer_id NULL hoặc chỉ gồm ký tự trắng (dấu cách, tab, xuống dòng).
SELECT DISTINCT unit_id FROM scope
WHERE customer_id IS NULL
   OR regexp_full_match(customer_id, '\s*')
-- Q04
-- Validity: kiểu gốc phải là số nguyên, amount không NULL/âm, status thuộc miền hợp đồng.
SELECT DISTINCT unit_id FROM scope
WHERE NOT coalesce(amount_is_integer, FALSE)
   OR amount_vnd IS NULL
   OR amount_vnd < 0
   OR status IS NULL
   OR status NOT IN ('pending', 'paid', 'cancelled', 'refunded')
-- Q05
-- Uniqueness: một khóa nguồn xuất hiện nhiều hơn một hàng; mỗi khóa tính một lần.
SELECT unit_id FROM scope
GROUP BY order_id, source_seq, unit_id
HAVING count(*) > 1
-- Q06
-- Timeliness: ingest_ts - event_at phải nằm trong [0 s, 300 s]; thiếu mốc thì không chứng minh được đúng hạn.
SELECT DISTINCT unit_id FROM scope
WHERE event_at IS NULL
   OR ingest_ts IS NULL
   OR ingest_ts < event_at
   OR ingest_ts > event_at + INTERVAL 300 SECOND
