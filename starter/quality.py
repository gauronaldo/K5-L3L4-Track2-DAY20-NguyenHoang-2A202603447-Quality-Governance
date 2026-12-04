from lib.types import BatchAction, RuleResult, RuleSpec

# Thứ tự mức nặng của action trong một lô: PASS < WARN < QUARANTINE < HOLD.
ACTION_ORDER: dict[str, int] = {"PASS": 0, "WARN": 1, "QUARANTINE": 2, "HOLD": 3}


def summarize_rule(rule: RuleSpec, eligible_count: int, bad_ids: list[str]) -> RuleResult:
    """Nhận đặc tả rule, số đơn vị đủ điều kiện và danh sách ID lỗi có thể lặp.
    Trả RuleResult có ID chuẩn hóa, tỷ lệ đạt, outcome, severity và action.
    Mẫu số 0 cho NO_DATA và tỷ lệ None. Báo lỗi nếu số ID lỗi phân biệt vượt mẫu số.
    Q01 có 2/3 đơn vị lỗi, tỷ lệ đạt là 1/3. Q06 có 1/20 đơn vị lỗi vẫn đạt 0,95.
    """
    if eligible_count < 0:
        raise ValueError(f"{rule.rule_id}: mẫu số âm ({eligible_count})")
    unique_bad = sorted({str(identifier) for identifier in bad_ids if identifier is not None})
    if len(unique_bad) > eligible_count:
        raise ValueError(
            f"{rule.rule_id}: {len(unique_bad)} ID lỗi vượt mẫu số {eligible_count}")

    rule_id = rule.rule_id.strip().upper()
    severity = rule.severity.strip().upper()

    # Mẫu số rỗng: không có bằng chứng, không được coi là PASS.
    if eligible_count == 0:
        action: BatchAction = "WARN" if severity == "WARN" else "HOLD"
        return RuleResult(rule_id, 0, unique_bad, None, "NO_DATA", severity, action)

    good = eligible_count - len(unique_bad)
    pass_rate = good / eligible_count
    # So ngưỡng bằng nhân chéo để tránh sai số dấu phẩy động tại đúng biên (19/20 = 95 %).
    passed = good * 100 >= rule.threshold * eligible_count
    outcome = "PASS" if passed else "FAIL"
    action = "PASS" if passed else rule.action
    return RuleResult(rule_id, eligible_count, unique_bad, pass_rate, outcome, severity, action)


def decide_action(results: list[RuleResult]) -> BatchAction:
    """Nhận danh sách RuleResult của cùng lô.
    Trả BatchAction nghiêm trọng nhất theo thứ tự của rule.
    Danh sách rỗng trả PASS.
    Một kết quả WARN và một kết quả QUARANTINE cho action QUARANTINE.
    """
    action: BatchAction = "PASS"
    for result in results:
        if result.action not in ACTION_ORDER:
            raise ValueError(f"{result.rule_id}: action lạ {result.action!r}")
        if ACTION_ORDER[result.action] > ACTION_ORDER[action]:
            action = result.action
    return action
