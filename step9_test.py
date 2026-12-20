"""Bước 9b: verify tool gsc_list_sitemaps."""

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

            tools = [t.name for t in (await s.list_tools()).tools]
            print("Tools:", tools)
            print("Số tool:", len(tools))

            # 1. property hợp lệ
            res = await s.call_tool("gsc_list_sitemaps", {"site_url": SITE})
            print("\n--- property hợp lệ ---")
            print("isError:", res.isError)
            d = json.loads(res.content[0].text)
            print("count:", d["count"])
            for sm in d["sitemaps"]:
                print(f"  {sm['path']}")
                print(f"    is_index={sm['is_index']} errors={sm['errors']} "
                      f"warnings={sm['warnings']} has_problem={sm['has_problem']}")
                print(f"    contents={sm['contents']}")

            # 2. property ngoài allowlist
            res = await s.call_tool("gsc_list_sitemaps",
                                    {"site_url": "sc-domain:example.com"})
            print("\n--- ngoài allowlist ---")
            print("isError:", res.isError)
            print(res.content[0].text[:200])


if __name__ == "__main__":
    asyncio.run(main())