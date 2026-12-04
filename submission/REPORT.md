# Báo cáo công bố orders

Trả lời năm câu R7 bằng kết quả của chính lần chạy đã nộp. Mỗi câu 3–6 câu văn, toàn báo cáo tối đa 2 trang. Nêu số đo hoặc ID, đường dẫn và cơ chế tạo kết quả.

Giữ các tiêu đề và viết câu trả lời ngay dưới dòng nguồn số liệu.

## R1 · Chất lượng và đối soát

Trên dữ liệu tích hợp, từng chiều có bao nhiêu đơn vị lỗi và action nào được áp dụng? Rule nào dùng `WARN` thay cho `HOLD`, và điều gì xảy ra nếu đổi mức? Vì sao Gold so theo nhóm? Dẫn chênh lệch O-1042.

Nguồn số liệu: `results/quality.json` (khóa `integration`), `results/integration.json`, `results/gate.json` (`hold.order_diffs`).

Trên 4.262 envelope tích hợp, sáu phép đo cho: Q01 accuracy 32/4.054 khóa `(order_id, source_seq)` lỗi → `HOLD`; Q02 consistency 8/2.000 đơn tại cutoff → `HOLD`; Q03 completeness 9/4.252 lần nhận → `QUARANTINE`; Q04 validity 27/4.252 → `QUARANTINE`; Q05 uniqueness 162/4.090 khóa trùng → `WARN`; Q06 timeliness 60/4.252 trễ, tỷ lệ 98,6 % ≥ 95 % nên `PASS` nhưng vẫn bật `late_receipt_notice = WARN`. `intake_action` của lô là `HOLD`, nên ứng viên ngây thơ bị giữ (`naive_decision = HOLD`); sau khi cách ly 107 lần nhận theo `(rule_id, run_id)` lượt khôi phục mới `PUBLISH` 1.992 đơn Silver, 42 nhóm Gold, 358.429.000 VND. Q05 và Q06 dùng `WARN` vì trùng khóa đã được dedup xử lý (150 replay) và nhận trễ không làm sai giá trị; nếu nâng lên `HOLD`, mọi lô at-least-once bình thường đều bị chặn và Gold đứng yên vô cớ, còn nếu hạ Q01/Q02 xuống `WARN` thì số tiền sai sẽ lên dashboard. Gold so theo nhóm `(cutoff_utc, order_date_utc, region, currency)` vì tổng lô có thể che các chênh lệch triệt tiêu nhau giữa các nhóm. Trong ca hold, nhóm NORTH có 3 hàng/700.000 VND ở ứng viên so với 2 hàng/460.000 VND ở Silver, và `order_diffs` chỉ ra đúng O-1042: Silver 240.000 VND, ứng viên 480.000 VND do nhận lặp seq 42; con trỏ giữ `gold-prev`.

## R2 · Nguồn đối chứng

Chỉ ra một đơn cụ thể bị Q01 bắt nhưng qua Q04. Vì sao validity chưa đủ để bảo đảm accuracy và hệ thật cần nguồn đối chứng gì?

Nguồn số liệu: `results/quarantine.jsonl` (dòng `rule_id` = `Q01`), `data/integration/order_events.jsonl` (đọc dòng theo `raw_ref`), `data/integration/payments_ledger.csv`.

Dòng quarantine `rule_id = Q01`, `code = ACCURACY_MISMATCH`, `ingest_id = orders:0:816`, `raw_ref = order_events.jsonl#L817` là đơn O-00141 seq 2: `amount_vnd = 261500`, `status = paid`, `currency = VND`. Bản ghi này qua Q04 vì amount là số nguyên không âm và status thuộc miền hợp đồng, nhưng ledger ghi `O-00141,2,261000`, lệch 500 VND. Validity chỉ kiểm giá trị có "hình dạng" hợp lệ hay không; một con số đúng kiểu vẫn có thể sai so với sự thật nghiệp vụ. Muốn bảo đảm accuracy phải đối chiếu với một nguồn độc lập: trong hệ thật là sổ cái thanh toán từ cổng thanh toán hoặc ngân hàng (settlement report) theo khóa giao dịch, và snapshot trạng thái từ hệ OMS tại cùng cutoff cho Q02; thiếu dòng đối chứng cũng phải tính là vi phạm.

## R3 · Hợp đồng và RACI

Giải thích ba kết quả bằng reason trong JUnit. Đề xuất version, thời gian giữ song song hai cột và người duyệt khi đổi `status` sang `order_status`. Ghi một dòng RACI từ ownership, có đúng một A. Nếu làm S2, đối chiếu với datacontract-cli.

Nguồn số liệu: `results/ci/results.xml`, `results/ci/summary.json`, `contracts/ownership.yaml`.

`results/ci/results.xml` có 3 testcase, 2 failure: `minor_rename` (1.4.0 → 1.5.0) bị `BREAKING_REQUIRES_MAJOR` vì đổi tên sinh hai thay đổi `BREAKING` (`REMOVE status`, `ADD order_status` required), còn `major_unapproved` (2.0.0) bị `MISSING_CONSUMER_APPROVAL` vì registry rỗng; cả hai có fixture `SKIPPED`. `major_approved` đạt `MIGRATION_VERIFIED`, fixture `PASS`, vì ba phê duyệt khớp `to_version = 2.0.0` và SHA-256 `b48517a4…` của đúng tệp candidate, và migration alias `status → order_status` khớp miền giá trị. Đề xuất phát hành 1.5.0 thêm `order_status` optional song song với `status` (minor), giữ hai cột ít nhất 30 ngày để dashboard, tập huấn luyện và agent chuyển đổi, rồi mới phát hành 2.0.0 bỏ `status` kèm migration. Người duyệt là ba consumer `revenue_dashboard`, `cancel_training_set`, `orders_agent`, và chủ dữ liệu ký cuối. Dòng RACI: **A** `orders_owner`; **R** `orders_steward`, `platform_custodian`; **C** `privacy_officer`, `revenue_dashboard`, `cancel_training_set`, `orders_agent`. Không làm S2 nên chưa đối chiếu với datacontract-cli; cơ chế chọn người quyết định theo charter được kiểm thêm ở S10.

## R4 · Lineage và độ phủ

Nêu run ID thật của `normalize_orders` và đường tới `serving.orders_agent/order_status`. Coverage 2/3 cho phép kết luận gì về view và cần sự kiện nào để xác nhận?

Nguồn số liệu: `results/lineage/deck/events.jsonl`, `results/lineage/deck/impact.json`, `results/lineage/full/impact.json`.

Trong `results/lineage/deck/events.jsonl`, `normalize_orders` có runId `7924f02e-8cad-5692-bb04-7b3993fccb16` với START rồi COMPLETE, input `bronze.order_events` mang facet `version = delta:14` từ manifest Day 19; cùng runId này được ghi vào `_ol_run_id` của Silver. Đường đầy đủ là `source.orders/status → bronze.order_events/after.status → silver.orders/status → serving.orders_agent/order_status`. Ca deck quan sát 2/3 cạnh kỳ vọng: thiếu cạnh `source.orders/status → bronze.order_events/after.status`, nên từ nguồn chỉ kết luận được `POSSIBLE_IMPACT` cho view, trong khi từ Bronze trở đi là `CONFIRMED_IMPACT`. Nghĩa là thay đổi cột `status` ở Bronze chắc chắn chạm view agent, còn thay đổi ở nguồn thì chưa có bằng chứng quan sát. Để xác nhận cần cặp START/COMPLETE của job `ingest_orders` có facet `columnLineage` ghi cạnh đó; ca full bổ sung hai sự kiện này nên đạt coverage 3/3 và `CONFIRMED_IMPACT`. Ở ca hold, `publish_gold` phát `FAIL` không có output nên không tạo cạnh Gold.

## R5 · Quyền đọc và lưu giữ

Đối chiếu một allow và một deny theo request ID. Nêu một ca detector báo nhầm hoặc bỏ sót, hoặc ghi rõ kết quả quan sát nếu không có lỗi. Nhãn hợp đồng bảo vệ gì khi detector bỏ sót? Dựa trên Luật 91/2025/QH15 và Nghị định 356/2025/NĐ-CP, trường nào cần bảo vệ, view đáp ứng đến đâu và đề xuất giữ quarantine bao lâu? Dẫn điều khoản theo [LEGAL_NOTES](../docs/LEGAL_NOTES.md).

Nguồn số liệu: `results/audit.jsonl`, `results/access.json`, `results/pii.json` (`errors`), `docs/LEGAL_NOTES.md`.

`req-01` (agent_north, read, orders_agent, NORTH) được `ALLOW_REGION`, 1 truy vấn có tham số vùng lấy từ registry, trả O-1042 với `masked_email = n***@orders.invalid` và ghi chú `Gọi [PHONE] trước khi giao.`; `req-03` cùng principal nhưng tự khai SOUTH bị `REGION_DENIED`, `row_count = 0` và `sql_calls = 0`. Tổng cộng 2 allow, 6 deny, 8 dòng audit chỉ chứa từ vựng giới hạn, không có PII thô. Trên 120 câu công khai, detector đạt TP 78, FP 0, FN 0, `errors = []`; giới hạn còn lại là regex không nhận họ tên trong văn bản tự do hay số điện thoại nước ngoài như `+1 415 555 0134`. Khi detector bỏ sót, nhãn `restricted` trên `full_name`, `email`, `phone`, `national_id` trong `contracts/customers.odcs.yaml` vẫn bảo vệ vì view chỉ chiếu cột được phép, không bao giờ đưa các cột đó ra agent. Theo Nghị định 356/2025/NĐ-CP Điều 3 khoản 1, 7, họ tên, số điện thoại và số định danh là dữ liệu cá nhân cơ bản, còn email và `customer_id` liên kết được với người cụ thể theo khoản 11; view đáp ứng nguyên tắc đúng mục đích và tối thiểu của Luật 91/2025/QH15 Điều 3 khoản 2–4 ở mức thu hẹp cột và vùng, nhưng email đã che và mã đơn vẫn có thể hỗ trợ liên kết nên chưa phải khử nhận dạng theo Điều 2 khoản 11. Tôi đề xuất giữ quarantine 30 ngày cho đối soát và phát lại rồi xóa an toàn theo Luật 91 Điều 14 và Nghị định 356 Điều 9 khoản 2 điểm b–c; thời hạn này cần bộ phận pháp chế xác nhận trước khi áp dụng cho dữ liệu thật.
