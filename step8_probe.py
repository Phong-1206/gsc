"""Bước 8b: verify tool gsc_inspect_url."""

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

            print("Tools:", [t.name for t in (await s.list_tools()).tools])

            cases = [
                ("URL trong property",
                 {"site_url": SITE, "url": "https://dlteam.io.vn/"}),
                ("URL ngoài property",
                 {"site_url": SITE, "url": "https://example.com/"}),
                ("site_url ngoài allowlist",
                 {"site_url": "sc-domain:example.com", "url": "https://example.com/"}),
            ]
            for name, args in cases:
                res = await s.call_tool("gsc_inspect_url", args)
                print(f"\n--- {name} ---")
                print("isError:", res.isError)
                txt = res.content[0].text
                if res.isError:
                    print(txt[:300])
                else:
                    d = json.loads(txt)
                    print("verdict:", d["verdict"])
                    print("coverage_state:", d["coverage_state"])
                    print("last_crawl_time:", d["last_crawl_time"])
                    print("google_canonical:", d["google_canonical"])
                    print("sitemaps:", d["sitemaps"])


if __name__ == "__main__":
    asyncio.run(main())