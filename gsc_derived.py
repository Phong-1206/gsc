"""Hàm transform thuần: nhận rows từ API, trả insight. Không gọi API, không MCP."""


def striking_distance(
    rows: list[dict],
    min_position: float = 11.0,
    max_position: float = 20.0,
    min_impressions: int = 1,
    limit: int = 20,
    sort_by: str = "position",
) -> list[dict]:
    """Query đang ở trang 2 (position 11-20) nhưng có impression.

    Cơ hội: đẩy lên trang 1 sẽ tăng click.
    sort_by="position"    → query gần trang 1 trước (việc dễ làm nhất)
    sort_by="impressions" → query được thấy nhiều nhất trước (lợi nhất)
    """
    hits = [
        r for r in rows
        if min_position <= r["position"] <= max_position
        and r["impressions"] >= min_impressions
    ]
    if sort_by == "impressions":
        hits.sort(key=lambda r: (-r["impressions"], r["position"]))
    else:
        hits.sort(key=lambda r: (r["position"], -r["impressions"]))
    return hits[:limit]


def compare_periods(
    rows_current: list[dict],
    rows_previous: list[dict],
    limit: int = 20,
) -> dict:
    """So sánh 2 kỳ theo từng key. Key không tồn tại ở kỳ nào → field = None."""
    prev_by_key = {r["key"]: r for r in rows_previous}
    curr_by_key = {r["key"]: r for r in rows_current}

    items = []
    for key in set(prev_by_key) | set(curr_by_key):
        cur = curr_by_key.get(key)
        prev = prev_by_key.get(key)

        clicks_cur = cur["clicks"] if cur else 0
        clicks_prev = prev["clicks"] if prev else 0
        click_delta = clicks_cur - clicks_prev

        if prev and prev["clicks"] > 0:
            click_pct = round(click_delta / prev["clicks"] * 100, 1)
        else:
            click_pct = None

        if cur is None:
            status = "lost"
        elif prev is None:
            status = "new"
        else:
            status = "changed"

        pos_cur = cur["position"] if cur else None
        pos_prev = prev["position"] if prev else None

        items.append({
            "key": key,
            "status": status,
            "clicks_current": clicks_cur,
            "clicks_previous": clicks_prev,
            "click_delta": click_delta,
            "click_pct": click_pct,
            "impressions_current": cur["impressions"] if cur else None,
            "impressions_previous": prev["impressions"] if prev else None,
            "position_current": pos_cur,
            "position_previous": pos_prev,
            "position_delta": round(pos_cur - pos_prev, 1)
            if pos_cur is not None and pos_prev is not None else None,
        })

    items.sort(key=lambda x: abs(x["click_delta"]), reverse=True)
    total_cur = sum(r["clicks"] for r in rows_current)
    total_prev = sum(r["clicks"] for r in rows_previous)

    return {
        "summary": {
            "total_clicks_current": total_cur,
            "total_clicks_previous": total_prev,
            "click_delta": total_cur - total_prev,
            "click_pct": round((total_cur - total_prev) / total_prev * 100, 1)
            if total_prev > 0 else None,
            "keys_new": sum(1 for i in items if i["status"] == "new"),
            "keys_lost": sum(1 for i in items if i["status"] == "lost"),
            "keys_total": len(items),
        },
        "items": items[:limit],
        "items_omitted": max(0, len(items) - limit),
    }