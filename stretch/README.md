# Phần mở rộng

Cách kiểm và tính điểm ở [STRETCH](../docs/STRETCH.md).

## Trạng thái bài làm

Đã cài S5–S14 (chạy offline trên fixture). S1–S4 chưa làm vì cần công cụ ngoài (GX, datacontract-cli, OPA, Marquez/Docker).

| Mã | Kết quả phép kiểm công khai | Bằng chứng sinh ra |
|---|---|---|
| S5 | `tests/stretch/test_s5_draft.py`: 1/1 đạt (mock, 0 USD) | `results/stretch/draft.odcs.yaml`, `results/stretch/draft_review.json`, `results/llm_usage.jsonl` |
| S6–S8 | `tests/stretch/test_s6_s8.py`: 7/7 đạt | `results/stretch/erasure_plan.json` |
| S9–S10 | `tests/stretch/test_s9_s10.py`: 4/4 đạt | Dùng cho R3 trong `submission/REPORT.md` |
| S11–S14 | `tests/stretch/test_s11_s14.py`: 12/12 đạt (S12 round-trip MLflow và S13 parser cần `uv sync --locked --extra obs`) | Kiểm trên fixture |

## Điểm vào

| Mã | Lệnh hoặc điểm vào | Bằng chứng |
|---|---|---|
| S1 | `uv sync --locked --extra gx`, sau đó `python -m pytest tests/stretch/test_s1_gx.py` | GX Checkpoint so với Q03–Q05 |
| S2 | `python stretch/dcc_parity.py` | `results/stretch/dcc_parity.json` và ba tệp JUnit |
| S3 | `opa test policy/`, sau đó `python -m pytest tests/stretch/test_s3_opa_parity.py` | Quyết định Rego khớp PDP Python |
| S4 | `python run.py up`, `python stretch/replay_lineage.py`, `python run.py down` | `results/stretch/marquez_jobs.json` |
| S5 | `python stretch/draft_contract.py` | Báo cáo bốn lỗi và log chi phí chế độ mock |
| S6 | `volume.volume_check`, `freshness_check`, `baseline_band`, `distribution_check`, `slo_check` | Năm tín hiệu quan sát Ch5: volume, freshness, dải nền, phân phối và SLO |
| S7 | `training_gate.check_training` | ID feature đến sau giờ dự báo và đơn trùng split |
| S8 | `python stretch/erasure.py` | Kế hoạch xoá theo tài sản dẫn xuất |
| S9 | `unit_drift.classify_unit_change`, `unit_drift.unit_drift_check` | Đổi đơn vị major và tỷ lệ trung vị |
| S10 | `escalation.validate_raci`, `escalation.escalation_decision` | Một A, người quyết định và hạn phản hồi |
| S11 | `orchestrated_lineage.dag_run_events`, `derive_task_graph` | Sự kiện DAG/task có ParentRunFacet và đồ thị task |
| S12 | `training_lineage.training_run_record`, `training_event`, `log_to_mlflow` | Tag `lineage.*`, dataset input và facet `mlflow` |
| S13 | `quality_metrics.render_metrics`, `push_metrics` | Text exposition Prometheus, tùy chọn Pushgateway |
| S14 | `retention.contract_retention_days`, `retention_plan`, `dsar_deadlines` | Kế hoạch retention và hạn DSAR |

`ol_facets.py` là helper có sẵn để kiểm facet parent và jobType theo schema đã vendor.
