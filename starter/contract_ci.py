from typing import Literal

from lib.contracts import (contract_columns, contract_primary_key, enum, fixture_valid, logical_type,
                           migration_matches, valid_contract, version)
from lib.types import Approval, Change, CiResult, Contract, Migration, Ownership

# Mở rộng kiểu duy nhất được coi là tương thích (docs/CONTRACT_RULES.md).
WIDENING_TYPES = {("int", "bigint")}
BUMP_ORDER = {"patch": 0, "minor": 1, "major": 2}


def classify_changes(base: Contract, proposed: Contract) -> list[Change]:
    """Nhận hợp đồng ODCS base và candidate đã đọc.
    Trả danh sách Change có trường, dạng thay đổi và mức tương thích.
    Đổi tên được biểu diễn bằng hai thay đổi. Xét cả enum, khóa chính và mô tả.
    Đổi status thành order_status từ 1.4.0 lên 1.5.0 tạo 2 thay đổi phá tương thích.
    kind thuộc REMOVE, ADD, TYPE, REQUIRED, ENUM, DESCRIPTION, CLASSIFICATION, PRIMARY_KEY.
    classification là BREAKING hoặc COMPATIBLE theo docs/CONTRACT_RULES.md.
    Phần cột mất và cột thêm đã cấp sẵn. Cần bổ sung cột chung và khóa chính.

    Khi bị kẹt, xem docs/PSEUDOCODE.md và Ch4 s32–s44, Ch6 s59–s66 và s95.
    """
    old, new = contract_columns(base), contract_columns(proposed)
    changes = []
    for field in sorted(old.keys() - new.keys()):
        changes.append(Change(field, "REMOVE", "BREAKING", old[field]))
    for field in sorted(new.keys() - old.keys()):
        classification = "BREAKING" if new[field].get("required") else "COMPATIBLE"
        changes.append(Change(field, "ADD", classification, after=new[field]))
    # Cột chung: dùng logical_type, enum, required, description, classification.
    for field in sorted(old.keys() & new.keys()):
        before, after = old[field], new[field]

        old_type, new_type = logical_type(before), logical_type(after)
        if old_type != new_type:
            widening = (old_type, new_type) in WIDENING_TYPES
            changes.append(Change(field, "TYPE", "COMPATIBLE" if widening else "BREAKING",
                                  old_type, new_type))

        old_required, new_required = bool(before.get("required")), bool(after.get("required"))
        if old_required != new_required:
            # optional -> required phá consumer đang ghi NULL; chiều ngược lại thì tương thích.
            changes.append(Change(field, "REQUIRED", "BREAKING" if new_required else "COMPATIBLE",
                                  old_required, new_required))

        old_enum, new_enum = enum(before), enum(after)
        if old_enum != new_enum:
            if new_enum is None:
                widened = True                      # bỏ ràng buộc miền: mở rộng
            elif old_enum is None:
                widened = False                     # thêm ràng buộc miền mới: thu hẹp
            else:
                widened = set(old_enum) <= set(new_enum)
            if not (old_enum is not None and new_enum is not None
                    and set(old_enum) == set(new_enum)):
                changes.append(Change(field, "ENUM", "COMPATIBLE" if widened else "BREAKING",
                                      old_enum, new_enum))

        if before.get("description") != after.get("description"):
            changes.append(Change(field, "DESCRIPTION", "COMPATIBLE",
                                  before.get("description"), after.get("description")))

        if before.get("classification") != after.get("classification"):
            changes.append(Change(field, "CLASSIFICATION", "COMPATIBLE",
                                  before.get("classification"), after.get("classification")))

    # Khóa chính: so contract_primary_key(base) với contract_primary_key(proposed).
    old_key, new_key = contract_primary_key(base), contract_primary_key(proposed)
    if old_key != new_key:
        changes.append(Change(",".join(new_key) or ",".join(old_key), "PRIMARY_KEY", "BREAKING",
                              list(old_key), list(new_key)))
    return changes


def required_bump(changes: list[Change]) -> Literal["major", "minor", "patch"]:
    """Nhận danh sách Change từ phép so hợp đồng.
    Trả major, minor hoặc patch tối thiểu theo thay đổi nghiêm trọng nhất.
    Danh sách rỗng có mức tối thiểu patch.
    Thêm 1 cột optional và sửa 1 mô tả yêu cầu minor, ví dụ 1.4.0 lên 1.5.0.

    Khi bị kẹt, xem docs/PSEUDOCODE.md và Ch4 s32–s44, Ch6 s59–s66 và s95.
    """
    bump: Literal["major", "minor", "patch"] = "patch"
    for change in changes:
        if change.classification == "BREAKING":
            return "major"
        if change.kind != "DESCRIPTION":
            bump = "minor"
    return bump


def contract_gate(base: Contract, proposed: Contract, migration: Migration | None,
                  trusted_approvals: list[Approval], ownership: Ownership,
                  rows: list[dict[str, object]]) -> CiResult:
    """Nhận base, candidate, migration tùy chọn, registry phê duyệt tin cậy, ownership và các hàng fixture.
    Trả CiResult(decision, reason, fixture_check, changes). decision là PASS hoặc BLOCK.
    reason theo bảng "Thứ tự quyết định" trong docs/CONTRACT_RULES.md. Hai reason khi PASS là
    COMPATIBLE_CHANGE (không tăng major) và MIGRATION_VERIFIED (tăng major).
    fixture_check là SKIPPED khi chưa chạy fixture, PASS hoặc FAIL khi đã chạy.
    version(contract) trả bộ số (major, minor, patch). migration_matches và fixture_valid
    được cấp sẵn trong lib/contracts.py.
    Kiểm hình dạng và phiên bản trước khi kiểm phê duyệt, migration và fixture. Fixture rỗng không xác nhận migration.
    Đổi cột ở 1.5.0 bị BLOCK. Candidate 2.0.0 cần đủ phê duyệt khớp digest và fixture đạt.

    Khi bị kẹt, xem docs/PSEUDOCODE.md và Ch4 s32–s44, Ch6 s59–s66 và s95.
    """
    if (not valid_contract(base) or not valid_contract(proposed)
            or base.document["id"] != proposed.document["id"]):
        return CiResult("BLOCK", "INVALID_CONTRACT")
    changes = classify_changes(base, proposed)
    bump = required_bump(changes)
    old_version, new_version = version(base), version(proposed)
    major_increased = new_version[0] > old_version[0]

    if bump == "major" and not major_increased:
        return CiResult("BLOCK", "BREAKING_REQUIRES_MAJOR", changes=changes)

    if not _bump_satisfied(old_version, new_version, bump):
        return CiResult("BLOCK", "VERSION_BUMP_TOO_SMALL", changes=changes)

    if major_increased:
        # Phê duyệt chỉ tính khi gắn đúng version đích và đúng SHA-256 của tệp candidate.
        to_version = proposed.document["version"]
        approved = {item.consumer_id for item in trusted_approvals
                    if item.to_version == to_version and item.candidate_sha256 == proposed.sha256}
        if not ownership.required_consumers <= approved:
            return CiResult("BLOCK", "MISSING_CONSUMER_APPROVAL", changes=changes)
        if not migration_matches(base, proposed, migration):
            return CiResult("BLOCK", "MIGRATION_MISMATCH", changes=changes)

    # Fixture chỉ chạy khi mọi điều kiện trước đã qua; migration chỉ truyền khi tăng major.
    if not fixture_valid(proposed, rows, migration if major_increased else None):
        return CiResult("BLOCK", "FIXTURE_FAILED", "FAIL", changes)
    reason = "MIGRATION_VERIFIED" if major_increased else "COMPATIBLE_CHANGE"
    return CiResult("PASS", reason, "PASS", changes)


def _bump_satisfied(old: tuple[int, ...], new: tuple[int, ...], bump: str) -> bool:
    """Version mới phải tăng ít nhất ở mức bump yêu cầu (major > minor > patch)."""
    if new[0] != old[0]:
        return new[0] > old[0]
    if bump == "major":
        return False
    if new[1] != old[1]:
        return new[1] > old[1]
    if bump == "minor":
        return False
    return new[2] > old[2]
