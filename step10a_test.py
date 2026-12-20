"""Bước 10a: test hàm thuần bằng fake data. Không gọi API, không model."""

import json

from gsc_derived import compare_periods, striking_distance


def fake(key, clicks, impressions, position):
    return {"key": key, "clicks": clicks, "impressions": impressions,
            "ctr": round(clicks / impressions * 100, 2) if impressions else 0.0,
            "position": position}


ROWS = [
    fake("mcp server", 120, 900, 5.2),        # trang 1, không phải striking
    fake("gsc api", 8, 400, 12.4),            # striking, impression cao
    fake("search console", 3, 150, 18.9),     # striking
    fake("mcp tool", 0, 30, 24.1),            # position 24, ngoài range
    fake("claude mcp", 1, 80, 11.0),          # biên dưới, đúng range
    fake("gsc mcp", 0, 20, 20.0),             # biên trên, đúng range
]


def main():
    print("=== striking_distance (11-20) ===")
    hits = striking_distance(ROWS)
    for h in hits:
        print(f"  {h['key']:<20} pos={h['position']:<5} impr={h['impressions']}")
    assert len(hits) == 4, f"mong đợi 4, nhận {len(hits)}"
    assert hits[0]["key"] == "gsc mcp" or hits[0]["position"] == 11.0
    assert all(11.0 <= h["position"] <= 20.0 for h in hits)
    print("  OK: 4 hit, tất cả trong range, sort theo position tăng")


    print("\n=== striking_distance với min_impressions=50 ===")
    hits = striking_distance(ROWS, min_impressions=50)
    print(f"  {len(hits)} hit:", [h["key"] for h in hits])
    assert len(hits) == 3, f"mong đợi 3, nhận {len(hits)}"
    assert [h["key"] for h in hits] == ["claude mcp", "gsc api", "search console"]
    print("  OK: lọc được theo impression")

    print("\n=== compare_periods ===")
    prev = [
        fake("mcp server", 100, 800, 6.0),
        fake("gsc api", 8, 400, 12.4),
        fake("bi mat cu", 5, 60, 9.0),        # sẽ lost
    ]
    curr = [
        fake("mcp server", 120, 900, 5.2),    # tăng 20 click
        fake("gsc api", 8, 400, 12.4),        # không đổi
        fake("tu khoa moi", 15, 90, 7.5),     # new, tăng 15 click
    ]
    result = compare_periods(curr, prev)
    print("summary:", json.dumps(result["summary"], ensure_ascii=False))
    for i in result["items"]:
        print(f"  {i['key']:<15} {i['status']:<8} clicks {i['clicks_previous']}→{i['clicks_current']} "
              f"(delta {i['click_delta']:+d}) pos {i['position_previous']}→{i['position_current']}")
    
    assert result["items"][2]["position_current"] is None   # "bi mat cu" lost
    assert result["items"][1]["position_previous"] is None  # "tu khoa moi" new

    s = result["summary"]
    assert s["keys_new"] == 1, f"new={s['keys_new']}"
    assert s["keys_lost"] == 1, f"lost={s['keys_lost']}"
    assert s["click_delta"] == 30, f"delta={s['click_delta']}"
    # sắp xếp theo abs(click_delta): mcp server (20) > tu khoa moi (15) > bi mat cu (-5)
    assert result["items"][0]["key"] == "mcp server"
    print("  OK: new/lost đúng, delta đúng, sort theo abs delta")

    print("\n=== compare_periods: kỳ trước clicks = 0 ===")
    r = compare_periods([fake("a", 5, 50, 3.0)], [fake("a", 0, 10, 30.0)])
    assert r["items"][0]["click_pct"] is None
    print("  OK: click_pct = None khi kỳ trước = 0 (không chia cho 0)")

    print("\n=== TẤT CẢ PASS ===")


if __name__ == "__main__":
    main()