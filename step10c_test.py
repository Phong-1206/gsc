"""Bước 10c: verify sort_by cho striking_distance."""

import asyncio
import json
import sys
from pathlib import Path

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

from gsc_derived import striking_distance

SITE = "sc-domain:dlteam.io.vn"


def fake(key, impressions, position):
    return {"key": key, "clicks": 0, "impressions": impressions,
            "ctr": 0.0, "position": position}


def test_pure():
    rows = [fake("a", 80, 11.0), fake("b", 400, 12.4),
            fake("c", 150, 18.9), fake("d", 20, 20.0)]

    by_pos = striking_distance(rows, sort_by="position")
    print("sort_by=position   :", [(r["key"], r["position"]) for r in by_pos])
    assert [r["key"] for r in by_pos] == ["a", "b", "c", "d"]

    by_imp = striking_distance(rows, sort_by="impressions")
    print("sort_by=impressions:", [(r["key"], r["impressions"]) for r in by_imp])
    assert [r["key"] for r in by_imp] == ["b", "c", "a", "d"]

    # mặc định phải là position
    default = striking_distance(rows)
    assert [r["key"] for r in default] == ["a", "b", "c", "d"]
    print("mặc định = position: OK")


async def test_mcp():
    params = StdioServerParameters(
        command=sys.executable,
        args=[str(Path(__file__).with_name("server_gsc.py"))],
    )
    async with stdio_client(params) as (r, w):
        async with ClientSession(r, w) as s:
            await s.initialize()

            for t in (await s.list_tools()).tools:
                if t.name == "gsc_striking_distance":
                    enum = t.inputSchema["properties"]["sort_by"]["enum"]
                    print("\nschema sort_by enum:", enum)
                    assert enum == ["position", "impressions"]

            # data thật: 3 query pos 48/92/3 -> mở rộng range để thấy cả 3
            for sb in ("position", "impressions"):
                res = await s.call_tool("gsc_striking_distance", {
                    "site_url": SITE, "min_position": 1.0,
                    "max_position": 100.0, "sort_by": sb,
                })
                d = json.loads(res.content[0].text)
                print(f"  sort_by={sb:<12} sort_by field={d['sort_by']:<12} "
                      f"rows={[(r['key'], r['position']) for r in d['rows']]}")

            res = await s.call_tool("gsc_striking_distance", {
                "site_url": SITE, "sort_by": "banana",
            })
            print("\nsort_by sai → isError:", res.isError)
            print(" ", res.content[0].text[:120])


def main():
    print("=== test hàm thuần ===")
    test_pure()
    print("\n=== test qua MCP ===")
    asyncio.run(test_mcp())
    print("\n=== TẤT CẢ PASS ===")


if __name__ == "__main__":
    main()