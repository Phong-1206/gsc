"""Cô lập: lỗi ở gsc_client hay ở tool MCP."""

import gsc_client

SITE = "sc-domain:dlteam.io.vn"

print("=== resolve_date_range ===")
for off in (0, 1):
    start, end = gsc_client.resolve_date_range(28, off)
    print(f"  offset={off}: {start} → {end}")

print("\n=== search_performance với offset_periods ===")
for off in (0, 1):
    try:
        d = gsc_client.search_performance(SITE, days=28, dimension="query",
                                          limit=500, offset_periods=off)
        print(f"  offset={off}: ok, {len(d['rows'])} rows, {d['from']}→{d['to']}")
    except Exception as e:
        print(f"  offset={off}: {type(e).__name__}: {e}")