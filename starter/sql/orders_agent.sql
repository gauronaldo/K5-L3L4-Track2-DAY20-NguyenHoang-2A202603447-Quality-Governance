CREATE OR REPLACE VIEW serving.orders_agent AS
-- Projection tối thiểu cho agent: không có customer_id, họ tên, điện thoại hay CCCD.
-- Email chỉ giữ ký tự đầu và tên miền; delivery_note đã được harness thay span PII.
SELECT o.order_id, c.region, o.status AS order_status, o.amount_vnd,
       CASE WHEN c.email LIKE '_%@_%'
            THEN left(c.email, 1) || '***@' || regexp_extract(c.email, '@([^@]+)$', 1)
       END AS masked_email,
       o.delivery_note AS delivery_note
FROM silver.orders o
JOIN customers c USING (customer_id)
