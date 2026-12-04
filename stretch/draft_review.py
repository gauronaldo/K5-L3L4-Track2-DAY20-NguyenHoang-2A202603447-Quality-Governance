from lib.contracts import contract_columns, contract_primary_key, enum
from lib.types import Contract


def review(document: dict, orders: Contract, customers: Contract) -> list[str]:
    """Nhận document ODCS dự thảo (dict đọc từ YAML) và hai đối tượng Contract chuẩn
    (lib.contracts.load_contract), không phải dict.
    Trả danh sách mã sai lệch, mỗi mã tối đa một lần: PHONE_CLASSIFICATION (nhãn phone khác
    customers), AMOUNT_REQUIRED (required của amount_vnd khác orders), STATUS_ENUM (miền status
    khác orders), PRIMARY_KEY (khóa chính khác orders). Bản nháp không đọc được thành hợp đồng
    được ghi nhận ở run() bằng mã INVALID_DRAFT.
    So cả thuộc tính thiếu và miền enum thiếu giá trị.
    Bản nháp mock có 4 sai lệch, trong đó enum status thiếu 1 giá trị.

    Khi bị kẹt, xem docs/PSEUDOCODE.md và B-M1 s97.
    """
    def columns(doc) -> dict:
        try:
            return {col["name"]: col for col in doc["schema"][0]["properties"]}
        except (KeyError, IndexError, TypeError):
            return {}

    def primary_key(cols: dict) -> tuple:
        keyed = [(col.get("primaryKeyPosition", 0), name) for name, col in cols.items()
                 if col.get("primaryKey")]
        return tuple(name for _, name in sorted(keyed))

    proposed = columns(document)
    order_cols, customer_cols = contract_columns(orders), contract_columns(customers)
    issues = []

    phone = proposed.get("phone")
    if phone is not None and phone.get("classification") != customer_cols["phone"].get("classification"):
        issues.append("PHONE_CLASSIFICATION")
    amount = proposed.get("amount_vnd") or {}
    if bool(amount.get("required")) != bool(order_cols["amount_vnd"].get("required")):
        issues.append("AMOUNT_REQUIRED")
    status = proposed.get("status") or {}
    draft_enum = enum(status) if status else None
    if set(draft_enum or []) != set(enum(order_cols["status"]) or []) or draft_enum is None:
        issues.append("STATUS_ENUM")
    if primary_key(proposed) != contract_primary_key(orders):
        issues.append("PRIMARY_KEY")
    return issues
