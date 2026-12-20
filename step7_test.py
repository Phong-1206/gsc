"""Bước 7: verify cursor, truncate, structuredContent."""

import asyncio
import json
import os
import sys
from pathlib import Path

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

SITE = "sc-domain:dlteam.io.vn"
SERVER = str(Path(__file__).with_name("server_gsc.py"))


async def run(env_extra: dict | None, label: str):
    params = StdioServerParameters(
        command=sys.executable, args=[SERVER], env={**os.environ, **(env_extra or {})}
    )
    print(f"\n########## {label} ##########")
    async with stdio_client(params) as (r, w):
        async with ClientSession(r, w) as s:
            await s.initialize()

            # --- trang 1: limit=2 ---
            res = await s.call_tool(
                "gsc_search_performance", {"site_url": SITE, "limit": 2}
            )
            p1 = json.loads(res.content[0].text)
            print("\n[trang 1] rows:", len(p1["rows"]),
                  "| next_cursor:", (p1["next_cursor"] or "null")[:12])
            print("  structuredContent:", "CÓ" if res.structuredContent else "KHÔNG")

            if not p1["next_cursor"]:
                print("  (không có trang 2)")
                return

            # --- trang 2 ---
            res2 = await s.call_tool(
                "gsc_search_performance",
                {"site_url": SITE, "limit": 2, "cursor": p1["next_cursor"]},
            )
            p2 = json.loads(res2.content[0].text)
            print("[trang 2] rows:", len(p2["rows"]),
                  "| next_cursor:", p2["next_cursor"])
            print("  keys trang 2:", [r["key"] for r in p2["rows"]])
            print("  truncated:", p2.get("truncated", False))

            # --- cursor sai ---
            bad = await s.call_tool(
                "gsc_search_performance", {"site_url": SITE, "cursor": "abc###"}
            )
            print("\n[cursor sai] isError:", bad.isError)
            print(" ", bad.content[0].text[:150])


async def main():
    await run(None, "A. bình thường (MAX_CHARS mặc định 12000)")
    await run({"GSC_MAX_CONTENT_CHARS": "200"}, "B. truncate (MAX_CHARS=200)")


if __name__ == "__main__":
    asyncio.run(main())