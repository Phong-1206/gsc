"""Bước 5: verify schema cứng + allowlist. Không dùng model."""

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

            for t in (await s.list_tools()).tools:
                print(f"\n=== {t.name} ===")
                print("annotations:", t.annotations)
                print("schema:", json.dumps(t.inputSchema, ensure_ascii=False, indent=2))

            cases = [
                ("property ngoài allowlist",
                 {"site_url": "sc-domain:example.com"}),
                ("limit vượt cap",
                 {"site_url": SITE, "limit": 5000}),
                ("dimension không hợp lệ",
                 {"site_url": SITE, "dimension": "banana"}),
                ("case hợp lệ",
                 {"site_url": SITE, "days": 28, "dimension": "query", "limit": 10}),
            ]
            for name, args in cases:
                res = await s.call_tool("gsc_search_performance", args)
                print(f"\n--- {name} ---")
                print("isError:", res.isError)
                print(res.content[0].text[:250])


if __name__ == "__main__":
    asyncio.run(main())