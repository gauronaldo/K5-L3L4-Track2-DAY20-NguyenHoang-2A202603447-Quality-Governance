from datetime import datetime
from fractions import Fraction
import math
import statistics

DIRECTIONS = ("drop", "spike", "both")


def _is_number(value) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def _finite(value) -> bool:
    return _is_number(value) and math.isfinite(value)


def _non_negative(value, name: str) -> None:
    if not _finite(value) or value < 0:
        raise ValueError(f"{name} phải là số hữu hạn không âm")


def _aware(value: str) -> datetime:
    moment = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if moment.tzinfo is None or moment.utcoffset() is None:
        raise ValueError("Mốc thời gian cần có múi giờ")
    return moment


def volume_check(baseline: int, observed: int, minimum: float = 0.75) -> dict:
    """Nhận số hàng nền, số quan sát cùng cửa sổ và ngưỡng tối thiểu.
    Trả {"volume_ratio": float hoặc None, "action": "WARN" hoặc "PASS"}.
    Mẫu số 0 cho tỷ lệ None. Báo lỗi với số hàng âm hoặc ngưỡng ngoài đoạn từ 0 đến 1.
    260/1.000 = 0,26, thấp hơn 0,75 nên WARN.

    Khi bị kẹt, xem docs/PSEUDOCODE.md và Ch5 s45–s58.
    """
    _non_negative(baseline, "baseline")
    _non_negative(observed, "observed")
    if not _finite(minimum) or not 0 <= minimum <= 1:
        raise ValueError("Ngưỡng volume phải nằm trong [0, 1]")
    if baseline == 0:
        return {"volume_ratio": None, "action": "PASS"}
    ratio = observed / baseline
    return {"volume_ratio": ratio, "action": "WARN" if ratio < minimum else "PASS"}


def freshness_check(checked_at: str, latest_published_at: str, max_minutes: float = 15) -> dict:
    """Nhận thời điểm kiểm và mốc công bố mới nhất dạng ISO-8601 có múi giờ (chấp nhận hậu tố Z).
    Trả {"age_minutes": float, "action": "WARN" hoặc "PASS"}.
    WARN khi tuổi dữ liệu lớn hơn ngưỡng; đúng bằng ngưỡng vẫn PASS.
    Báo lỗi khi thiếu múi giờ, khi mốc công bố nằm sau thời điểm kiểm, hoặc ngưỡng không dương hay không hữu hạn.
    Kiểm 08:20, mốc mới nhất 08:01 cho 19 phút, lớn hơn 15 nên WARN.

    Khi bị kẹt, xem docs/PSEUDOCODE.md và Ch5 s45–s58.
    """
    if not _finite(max_minutes) or max_minutes <= 0:
        raise ValueError("Ngưỡng freshness phải dương và hữu hạn")
    checked, latest = _aware(checked_at), _aware(latest_published_at)
    if latest > checked:
        raise ValueError("Mốc công bố nằm sau thời điểm kiểm")
    age = (checked - latest).total_seconds() / 60
    return {"age_minutes": age, "action": "WARN" if age > max_minutes else "PASS"}


def baseline_band(history: list, observed, sensitivity: float = 3, direction: str = "drop") -> dict:
    """Nhận lịch sử cùng khung giờ, giá trị quan sát, hệ số nhạy và hướng theo dõi.
    Kỳ vọng là trung bình lịch sử, độ lệch chuẩn mẫu (n−1), dải là kỳ vọng ± sensitivity·std.
    Trả {"expected", "lower", "upper", "z_score", "action"} với các số làm tròn 2 chữ số.
    direction nhận "drop", "spike" hoặc "both"; WARN khi quan sát ra ngoài dải về phía theo dõi.
    Độ lệch chuẩn 0 cho z_score None và vẫn WARN nếu quan sát khác kỳ vọng theo hướng theo dõi.
    Báo lỗi khi lịch sử dưới 2 điểm, có giá trị âm, không phải số hoặc không hữu hạn (NaN, vô cực),
    sensitivity ≤ 0 hoặc không hữu hạn, direction lạ.
    Lịch sử 940, 984, 1.020 cho dải 861,13–1.101,53; hôm nay 260 nên z ≈ −18,0 và WARN.

    Khi bị kẹt, xem docs/PSEUDOCODE.md và Ch5 s45–s58.
    """
    if direction not in DIRECTIONS:
        raise ValueError(f"direction phải thuộc {DIRECTIONS}")
    if not _finite(sensitivity) or sensitivity <= 0:
        raise ValueError("sensitivity phải dương và hữu hạn")
    if not isinstance(history, (list, tuple)) or len(history) < 2:
        raise ValueError("Cần ít nhất 2 điểm lịch sử")
    for value in history:
        _non_negative(value, "history")
    _non_negative(observed, "observed")

    expected = statistics.fmean(history)
    std = statistics.stdev(history)
    lower, upper = expected - sensitivity * std, expected + sensitivity * std
    z_score = (observed - expected) / std if std else None
    dropped, spiked = observed < lower, observed > upper
    warn = {"drop": dropped, "spike": spiked, "both": dropped or spiked}[direction]
    return {"expected": round(expected, 2), "lower": round(lower, 2), "upper": round(upper, 2),
            "z_score": None if z_score is None else round(z_score, 2),
            "action": "WARN" if warn else "PASS"}


def distribution_check(history: list, observed: dict, value: str = "paid", sensitivity: float = 3) -> dict:
    """Nhận lịch sử số hàng theo trạng thái của từng lô (kết quả GROUP BY status) và lô quan sát.
    Tính tỷ trọng của trạng thái value trong mỗi lô rồi so bằng baseline_band(direction="both").
    Trả {"share", "expected", "lower", "upper", "z_score", "action"}.
    Báo lỗi khi một lô có tổng 0, khi số hàng âm hoặc không phải số.
    Ba lô trước có paid 22 %, 23 %, 21 %; lô thứ tư còn 4 % nên WARN.

    Khi bị kẹt, xem docs/PSEUDOCODE.md và Ch5 s45–s58.
    """
    def share(batch: dict) -> float:
        if not isinstance(batch, dict):
            raise ValueError("Mỗi lô phải là ánh xạ trạng thái sang số hàng")
        for count in batch.values():
            _non_negative(count, "số hàng")
        total = sum(batch.values())
        if total == 0:
            raise ValueError("Lô có tổng 0 không tính được tỷ trọng")
        return batch.get(value, 0) / total

    shares = [share(batch) for batch in history]
    current = share(observed)
    band = baseline_band(shares, current, sensitivity, direction="both")
    return {"share": round(current, 4)} | band


def slo_check(good: int, total: int, target: float = 0.99) -> dict:
    """Nhận số lượt tốt, tổng số lượt và mục tiêu SLO trong khoảng (0, 1).
    Trả {"sli": float hoặc None, "budget_remaining": float hoặc None, "action": "PASS" hoặc "WARN"}.
    budget_remaining = 1 − bad/((1 − target)·total), có thể âm. Tổng 0 cho None và PASS.
    So tại đúng biên bằng Fraction. Báo lỗi khi good > total, khi số âm, khi target ngoài (0, 1).
    199/200 = 0,995 ≥ 0,99 nên PASS với budget_remaining 0,5.

    Khi bị kẹt, xem docs/PSEUDOCODE.md và Ch5 s45–s58.
    """
    for number, name in ((good, "good"), (total, "total")):
        if not isinstance(number, int) or isinstance(number, bool) or number < 0:
            raise ValueError(f"{name} phải là số nguyên không âm")
    if good > total:
        raise ValueError("good không được lớn hơn total")
    if not _finite(target) or not 0 < target < 1:
        raise ValueError("target phải nằm trong (0, 1)")
    if total == 0:
        return {"sli": None, "budget_remaining": None, "action": "PASS"}
    goal = Fraction(str(target))
    sli = Fraction(good, total)
    budget = 1 - Fraction(total - good) / ((1 - goal) * total)
    return {"sli": float(sli), "budget_remaining": float(budget),
            "action": "PASS" if sli >= goal else "WARN"}
