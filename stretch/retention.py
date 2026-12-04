"""S14: lưu giữ dữ liệu (retention) và hạn xử lý yêu cầu của chủ thể dữ liệu.

Căn cứ (đọc docs/LEGAL_NOTES.md, không phải tư vấn pháp lý):
- Luật 91/2025/QH15 Điều 3 khoản 4: dữ liệu chỉ lưu trong thời gian phù hợp mục đích.
- Nghị định 356/2025/NĐ-CP Điều 9 khoản 2: dữ liệu lớn phải có chính sách lưu, xóa, hủy.
- Nghị định 356/2025/NĐ-CP Điều 29 khoản 1 điểm c: hồ sơ vi phạm lưu tối thiểu 5 năm kể từ ngày khắc phục xong.
- Nghị định 356/2025/NĐ-CP Điều 5 khoản 2–5: phản hồi 02 ngày làm việc, thực hiện trong 10/15/20 ngày.
"""
from datetime import datetime, timedelta

from lib.clock import parse_utc, utc


BREACH_MIN_YEARS = 5
UNIT_DAYS = {"d": 1, "day": 1, "days": 1, "y": 365, "year": 365, "years": 365}
# (thời hạn thực hiện, gia hạn tối đa) theo ngày, Điều 5 Nghị định 356/2025/NĐ-CP.
DSAR_RULES = {
    "withdraw": (15, 15), "restrict": (15, 15), "object": (15, 15),
    "access": (10, 10), "rectify": (10, 10),
    "delete": (20, 20),
    "protect": (15, 15),
}


def contract_retention_days(contract: dict) -> dict:
    """Nhận hợp đồng ODCS 3.2.0 đã nạp thành dict. Đọc slaProperties có property "retention".
    Trả {element: số ngày}; element thiếu thì dùng khóa "*". Đơn vị theo UNIT_DAYS
    (1 năm = 365 ngày, ghi rõ giả định). Đơn vị lạ thì ném ValueError.
    """
    days = {}
    for item in contract.get("slaProperties") or []:
        if item.get("property") != "retention":
            continue
        unit = str(item.get("unit", "")).lower()
        if unit not in UNIT_DAYS:
            raise ValueError(f"Đơn vị retention lạ: {item.get('unit')!r}")
        # Giả định 1 năm = 365 ngày (UNIT_DAYS), không tính ngày nhuận.
        days[item.get("element") or "*"] = int(item["value"]) * UNIT_DAYS[unit]
    return days


def retention_plan(assets: list, now: str) -> list:
    """Nhận tài sản [{"id", "kind": "personal" | "breach_record" | "aggregate",
    "created_at", "retention_days" (hoặc None), "legal_hold", "remediated_at" (chỉ breach_record)}]
    và thời điểm now UTC. Trả [{"id", "action", "expires_at"}] sắp theo id, action là:
    - "policy_violation" (expires_at None): personal thiếu retention_days; breach_record thiếu
      retention_days, có retention_days ngắn hơn 5 năm, hoặc chưa có remediated_at.
    - "keep": chưa hết hạn.
    - "retain_legal_hold": đã hết hạn nhưng legal_hold true.
    - "purge": đã hết hạn và không bị giữ.
    Mốc hết hạn = created_at + retention_days, riêng breach_record tính từ remediated_at và
    không sớm hơn remediated_at cùng ngày tháng của 5 năm sau. aggregate thiếu retention thì "keep"
    với expires_at None. expires_at dạng "...Z" hoặc None.
    """
    moment = parse_utc(now)
    plan = []
    for asset in sorted(assets, key=lambda a: a["id"]):
        days = asset.get("retention_days")
        kind = asset.get("kind")
        expires = None
        if kind == "breach_record":
            remediated = asset.get("remediated_at")
            if days is None or remediated is None:
                plan.append(_row(asset, "policy_violation"))
                continue
            fixed = parse_utc(remediated)
            floor = _add_years(fixed, BREACH_MIN_YEARS)
            expires = fixed + timedelta(days=days)
            if expires < floor:          # hồ sơ vi phạm lưu dưới 5 năm (Điều 29)
                plan.append(_row(asset, "policy_violation"))
                continue
        elif days is None:
            plan.append(_row(asset, "keep" if kind == "aggregate" else "policy_violation"))
            continue
        else:
            expires = parse_utc(asset["created_at"]) + timedelta(days=days)

        if moment < expires:
            action = "keep"
        elif asset.get("legal_hold"):
            action = "retain_legal_hold"
        else:
            action = "purge"
        plan.append(_row(asset, action, expires))
    return plan


def _row(asset: dict, action: str, expires: datetime | None = None) -> dict:
    return {"id": asset["id"], "action": action, "expires_at": utc(expires) if expires else None}


def _add_years(moment: datetime, years: int) -> datetime:
    try:
        return moment.replace(year=moment.year + years)
    except ValueError:               # 29/02 sang năm không nhuận
        return moment.replace(year=moment.year + years, day=28)


def dsar_deadlines(request_type: str, received_at: str, holidays: list | None = None,
                   extended: bool = False) -> dict:
    """Nhận loại yêu cầu (khóa của DSAR_RULES), mốc nhận UTC, danh sách ngày nghỉ "YYYY-MM-DD"
    và cờ đã gia hạn. Trả {"respond_by", "complete_by"} dạng "...Z":
    - respond_by: cộng 02 ngày làm việc (bỏ thứ Bảy, Chủ nhật và ngày nghỉ), giữ giờ nhận.
    - complete_by: cộng số ngày theo lịch của DSAR_RULES, cộng thêm phần gia hạn nếu extended.
    Loại yêu cầu lạ thì ném ValueError. Ngày tính theo UTC để bài kiểm ổn định.
    """
    if request_type not in DSAR_RULES:
        raise ValueError(f"Loại yêu cầu lạ: {request_type!r}")
    received = parse_utc(received_at)
    off_days = set(holidays or [])
    respond, counted = received, 0
    while counted < 2:
        respond += timedelta(days=1)
        if respond.weekday() < 5 and respond.date().isoformat() not in off_days:
            counted += 1
    complete_days, extension = DSAR_RULES[request_type]
    complete = received + timedelta(days=complete_days + (extension if extended else 0))
    return {"respond_by": utc(respond), "complete_by": utc(complete)}
