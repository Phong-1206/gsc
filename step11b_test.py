"""Bước 11b: verify cache hit/miss, không sai kết quả."""

import asyncio
import json
import os
import sys
import time
from pathlib import Path

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

SITE = "sc-domain:dlteam.io.vn"
SERVER = str(Path(__file__).with_name("server_gsc.py"))


async def run_case(label: str, ttl: str):
    print(f"\n########## {label} (GSC_CACHE_TTL={ttl}) ##########")
    params = StdioServerParameters(
        command=sys.executable, args=[SERVER],
        env={**os.environ, "GSC_CACHE_TTL": ttl},
    )
    async with stdio_client(params) as (r, w):
        async with ClientSession(r, w) as s:
            await s.initialize()
            args = {"site_url": SITE, "days": 28, "limit": 5}

            t0 = time.perf_counter()
            r1 = json.loads((await s.call_tool("gsc_search_performance", args)).content[0].text)
            ms1 = int((time.perf_counter() - t0) * 1000)

            t0 = time.perf_counter()
            r2 = json.loads((await s.call_tool("gsc_search_performance", args)).content[0].text)
            ms2 = int((time.perf_counter() - t0) * 1000)

            print(f"  lần 1: {ms1:>4}ms  cache={r1['_cache']}")
            print(f"  lần 2: {ms2:>4}ms  cache={r2['_cache']}")
            print(f"  rows giống nhau: {r1['rows'] == r2['rows']}")
            print(f"  nhanh hơn: {ms1 > ms2}")

            # args khác → phải miss
            r3 = json.loads((await s.call_tool(
                "gsc_search_performance",
                {"site_url": SITE, "days": 7, "limit": 5})).content[0].text)
            print(f"  days=7 (args khác): cache.hit={r3['_cache']['hit']}")
            return r1, r2, r3


async def test_inspect():
    print("\n########## inspect_url cache ##########")
    params = StdioServerParameters(
        command=sys.executable, args=[SERVER],
        env={**os.environ, "GSC_CACHE_TTL": "900"},
    )
    async with stdio_client(params) as (r, w):
        async with ClientSession(r, w) as s:
            await s.initialize()
            args = {"site_url": SITE, "url": "https://dlteam.io.vn/"}
            a = json.loads((await s.call_tool("gsc_inspect_url", args)).content[0].text)
            b = json.loads((await s.call_tool("gsc_inspect_url", args)).content[0].text)
            print(f"  lần 1: cache={a['_cache']}")
            print(f"  lần 2: cache={b['_cache']}")
            print(f"  verdict giống: {a['verdict'] == b['verdict']}")


async def main():
    r1, r2, r3 = await run_case("A. cache BẬT", "900")
    assert r1["_cache"]["hit"] is False
    assert r2["_cache"]["hit"] is True
    assert r2["_cache"]["ttl_seconds"] == 900
    assert r1["rows"] == r2["rows"], "cache trả kết quả khác!"
    assert r3["_cache"]["hit"] is False, "args khác phải miss"

    _, t2, _ = await run_case("B. cache TẮT", "0")
    assert t2["_cache"]["hit"] is False

    await test_inspect()
    print("\n=== TẤT CẢ PASS ===")


if __name__ == "__main__":
    asyncio.run(main())