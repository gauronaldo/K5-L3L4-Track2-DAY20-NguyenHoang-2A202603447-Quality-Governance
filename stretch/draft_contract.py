import argparse
import re
import sys
from pathlib import Path

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from lib.contracts import load_contract
from lib.io import canonical, read_jsonl, write_json, write_text
from lib.llm import draft
from lib.paths import CONTRACTS, DATA, RESULTS
from stretch.draft_review import review

SAMPLE_LIMIT = 50
FENCE = re.compile(r"\A```(?:ya?ml)?\s*\n(.*?)\n?```\s*\Z", re.DOTALL)
PROMPT = (
    "Bạn là kỹ sư dữ liệu. Từ các bản ghi mẫu, viết bản nháp hợp đồng dữ liệu ODCS 3.2.0 dạng YAML "
    "cho bảng orders. Chỉ trả YAML, không giải thích. Cấu trúc: apiVersion v3.2.0, kind DataContract, "
    "id, version, schema là danh sách một phần tử có name và properties; mỗi property có name, "
    "logicalType, required, và khi phù hợp primaryKey, primaryKeyPosition, enum dạng [{value: ...}], "
    "classification (public, internal, restricted)."
)


def run(out):
    """Nhận thư mục results cần ghi bản nháp, đối chiếu và usage.
    Trả danh sách vấn đề từ bản nháp so với hợp đồng chuẩn.
    Xử lý YAML sai hoặc YAML bọc trong code fence. Mặc định mock.
    Mẫu tối đa 50 lần nhận cho bản nháp mock có 4 sai lệch.

    Khi bị kẹt, xem docs/PSEUDOCODE.md và B-M1 s97.
    """
    # Chỉ gửi trường nghiệp vụ có cấu trúc; bỏ delivery_note (văn bản tự do có thể chứa PII)
    # và customer_id (liên kết được với cá nhân), tối đa 50 lần nhận.
    keep = ("order_id", "status", "amount_vnd", "currency", "event_at")
    samples = [{key: row["after"].get(key) for key in keep}
               for row in read_jsonl(DATA / "integration/order_events.jsonl")[:SAMPLE_LIMIT]
               if isinstance(row, dict) and isinstance(row.get("after"), dict)]
    messages = [
        {"role": "system", "content": PROMPT},
        {"role": "user", "content": "Các lần nhận mẫu (JSON):\n" + canonical(samples)},
    ]
    reply = draft(messages, out)
    write_text(out / "stretch/draft.odcs.yaml", reply)

    document = _parse(reply)
    if document is None:
        issues = ["INVALID_DRAFT"]
    else:
        issues = review(document, load_contract(CONTRACTS / "orders.odcs.yaml"),
                        load_contract(CONTRACTS / "customers.odcs.yaml"))
    write_json(out / "stretch/draft_review.json", {"samples": len(samples), "issues": issues})
    return issues


def _parse(reply: str):
    """Đọc YAML, bỏ code fence nếu có; trả None khi không phải hợp đồng ODCS dùng được."""
    text = FENCE.sub(r"\1", reply.strip())
    try:
        document = yaml.safe_load(text)
    except yaml.YAMLError:
        return None
    try:
        properties = document["schema"][0]["properties"]
    except (KeyError, IndexError, TypeError):
        return None
    if not isinstance(properties, list) or not all(isinstance(p, dict) and "name" in p for p in properties):
        return None
    return document


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="So bản nháp ODCS với hợp đồng chuẩn")
    parser.add_argument("--out", type=Path, default=RESULTS)
    print("\n".join(run(parser.parse_args().out)))
