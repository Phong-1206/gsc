"""Bước 10b: verify 2 derived tool qua MCP."""

import asyncio
import json
import sys
from pathlib import Path

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

SITE = "sc-domain:dlteam.io.vn"


async def main():
    params = StdioServerParameters(
        command=sys.executable,
        args=[str(Path(__file__).with_name("server_gsc.py"))],
    )
    async with stdio_client(params) as (r, w):
        async with ClientSession(r, w) as s:
            await s.initialize()
            names = [t.name for t in (await s.list_tools()).tools]
            print(f"Tools ({len(names)}):", names)

            print("\n--- striking_distance (11-20) ---")
            res = await s.call_tool("gsc_striking_distance", {"site_url": SITE})
            print("isError:", res.isError)
            d = json.loads(res.content[0].text)
            print(f"scanned_rows={d['scanned_rows']} count={d['count']}")
            print("rows:", [(r["key"], r["position"]) for r in d["rows"]])

            print("\n--- striking_distance mở rộng 1-100 ---")
            res = await s.call_tool("gsc_striking_distance",
                                    {"site_url": SITE, "min_position": 1.0, "max_position": 100.0})
            d = json.loads(res.content[0].text)
            print(f"count={d['count']} rows:", [(r["key"], r["position"]) for r in d["rows"]])

            print("\n--- compare_periods 28 ngày / query ---")
            res = await s.call_tool("gsc_compare_periods", {"site_url": SITE})
            print("isError:", res.isError)
            raw = res.content[0].text
            if res.isError:
                print("RAW ERROR:", raw[:800])
            else:
                d = json.loads(raw)
                print("summary:", json.dumps(d["summary"], ensure_ascii=False))
                for i in d["items"]:
                    print(f"  {i['key']:<15} {i['status']:<8} "
                          f"clicks {i['clicks_previous']}→{i['clicks_current']} "
                          f"pos {i['position_previous']}→{i['position_current']}")

            print("\n--- ngoài allowlist ---")
            res = await s.call_tool("gsc_compare_periods", {"site_url": "sc-domain:example.com"})
            print("isError:", res.isError, "|", res.content[0].text[:150])


if __name__ == "__main__":
    asyncio.run(main())