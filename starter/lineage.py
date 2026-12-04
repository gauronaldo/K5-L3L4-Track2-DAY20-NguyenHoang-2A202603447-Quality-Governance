from collections import defaultdict, deque

from lib.clock import parse_utc
from lib.runevent import column_lineage_facet, dataset, to_wire
from lib.types import ColumnEdge, ColumnRef, DatasetRef, ImpactResult, RunContext


def reachable(origin: ColumnRef, edges: set[ColumnEdge]) -> dict[ColumnRef, list[ColumnRef]]:
    """Cấp sẵn: duyệt theo chiều rộng, trả {cột tới được: đường đi từ origin}, kể cả origin."""
    neighbors = defaultdict(list)
    for edge in sorted(edges):
        neighbors[edge.source].append(edge.target)
    visited = {origin: [origin]}
    queue = deque([origin])
    while queue:
        node = queue.popleft()
        for child in neighbors[node]:
            if child not in visited:
                visited[child] = visited[node] + [child]
                queue.append(child)
    return visited


def build_run_event(context: RunContext, event_type: str, inputs: list[DatasetRef],
                    outputs: list[DatasetRef], column_edges: list[ColumnEdge]) -> dict:
    """Nhận ngữ cảnh run, loại sự kiện, danh sách dataset vào, ra và cạnh cấp cột.
    Trả đối tượng RunEvent hợp lệ theo schema OpenLineage kèm facet thích hợp.
    FAIL và START không công bố output thành công. Dataset thiếu version bỏ qua facet version.
    Một job thành công có 2 sự kiện chung runId, START và COMPLETE, với input có thể mang delta:14.
    Helper: dataset(ref) hoặc dataset(ref, column_lineage_facet(ref, column_edges)) và
    to_wire(context, event_type, inputs, outputs). dataset tự thêm facet version khi ref.version có giá trị.

    Khi bị kẹt, xem docs/PSEUDOCODE.md và Ch5 s45–s58, Ch7 s75–s77 và s96.
    """
    if event_type not in {"START", "COMPLETE", "FAIL"}:
        raise ValueError("Loại sự kiện lineage chưa được hỗ trợ")
    sources = [dataset(ref) for ref in sorted(inputs)]
    # Chỉ run hoàn thành mới công bố output và ánh xạ cột; START/FAIL không tạo cạnh.
    targets = []
    if event_type == "COMPLETE":
        targets = [dataset(ref, column_lineage_facet(ref, column_edges)) for ref in sorted(outputs)]
    return to_wire(context, event_type, sources, targets)


def trace_impact(events: list[dict], origin: ColumnRef, run_ids: set[str],
                 expected_edges: set[ColumnEdge]) -> ImpactResult:
    """Nhận RunEvent, cột gốc, tập runId của lô và tập cạnh kỳ vọng.
    Trả ImpactResult(coverage, observed_edges, impacts, paths):
    coverage là chuỗi "n/m"; observed_edges là danh sách ColumnEdge không trùng, đã sắp xếp;
    impacts là {"serving.orders_agent/order_status": "CONFIRMED_IMPACT" hoặc "POSSIBLE_IMPACT"},
    khóa dạng "<dataset>/<field>", không gồm origin; paths cùng khóa, giá trị là list[ColumnRef].
    Hàm reachable ở trên đã cấp phần duyệt đồ thị.
    Bỏ run thiếu terminal thành công. Đồ thị có thể lặp cạnh hoặc có chu trình.
    Quan sát 2 trong 3 cạnh kỳ vọng cho độ phủ 2/3. Đường phụ thuộc cạnh thiếu chỉ có thể là POSSIBLE_IMPACT.

    Khi bị kẹt, xem docs/PSEUDOCODE.md và Ch5 s45–s58, Ch7 s75–s77 và s96.
    """
    runs: dict[str, list[dict]] = defaultdict(list)
    for event in events:
        run_id = (event.get("run") or {}).get("runId") if isinstance(event, dict) else None
        if run_id in run_ids:
            runs[run_id].append(event)

    observed: set[ColumnEdge] = set()
    for run_events in runs.values():
        terminal = _completed_terminal(run_events)
        if terminal is None:
            continue
        for output in terminal.get("outputs") or []:
            facet = (output.get("facets") or {}).get("columnLineage") or {}
            for field, mapping in (facet.get("fields") or {}).items():
                target = ColumnRef(output["namespace"], output["name"], field)
                for source in mapping.get("inputFields") or []:
                    observed.add(ColumnEdge(
                        ColumnRef(source["namespace"], source["name"], source["field"]), target))

    coverage = f"{len(expected_edges & observed)}/{len(expected_edges)}"
    confirmed = reachable(origin, observed)
    possible = reachable(origin, observed | expected_edges)
    impacts: dict[str, str] = {}
    paths: dict[str, list[ColumnRef]] = {}
    for node in sorted(possible):
        if node == origin:
            continue
        key = f"{node.name}/{node.field}"
        if node in confirmed:
            impacts[key], paths[key] = "CONFIRMED_IMPACT", confirmed[node]
        else:
            impacts[key], paths[key] = "POSSIBLE_IMPACT", possible[node]
    return ImpactResult(coverage, sorted(observed), impacts, paths)


def _completed_terminal(run_events: list[dict]) -> dict | None:
    """Trả sự kiện COMPLETE khi run có đúng START rồi COMPLETE của cùng một job, ngược lại None."""
    if len(run_events) != 2:
        return None
    try:
        ordered = sorted(run_events, key=lambda e: parse_utc(e["eventTime"]))
    except (KeyError, TypeError, ValueError):
        return None
    if [e.get("eventType") for e in ordered] != ["START", "COMPLETE"]:
        return None
    jobs = {((e.get("job") or {}).get("namespace"), (e.get("job") or {}).get("name"))
            for e in ordered}
    return ordered[1] if len(jobs) == 1 else None
