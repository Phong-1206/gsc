"""Bước 11c: verify rate limiter chỉ chặn cache MISS."""

import asyncio
import json
import os
import sys
from pathlib import Path

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

SITE = "sc-domain:dlteam.io.vn"
SERVER = str(Path(__file__).with_name("server_gsc.py"))


async def run(label: str, env_extra: dict, cases: list[dict]):
    print(f"\n########## {label} ##########")
    params = StdioServerParameters(
        command=sys.executable, args=[SERVER],
        env={**os.environ, "GSC_CACHE_TTL": "900", **env_extra},
    )
    async with stdio_client(params) as (r, w):
        async with ClientSession(r, w) as s:
            await s.initialize()
            for i, args in enumerate(cases, 1):
                res = await s.call_tool("gsc_search_performance",
                                        {"site_url": SITE, **args})
                if res.isError:
                    print(f"  {i}. {args} → isError: True")
                    print(f"     {res.content[0].text[:180]}")
                else:
                    d = json.loads(res.content[0].text)
                    print(f"  {i}. {args} → ok, hit={d['_cache']['hit']}")


async def main():
    # A: giới hạn 3 calls / 60s, 5 args KHÁC NHAU → call 4,5 phải bị chặn
    await run("A. max=3, 5 args khác nhau (đều miss)", {"GSC_RATE_MAX_CALLS": "3"},
              [{"days": d, "limit": 5} for d in (7, 10, 14, 21, 28)])

    # B: cùng args → lần 2,3 là cache hit, KHÔNG bị tính vào rate limit
    await run("B. max=2, cùng args (hit không tính)", {"GSC_RATE_MAX_CALLS": "2"},
              [{"days": 28, "limit": 5}] * 4)

    # C: tắt rate limit
    await run("C. max=0 (tắt)", {"GSC_RATE_MAX_CALLS": "0"},
              [{"days": d, "limit": 5} for d in (7, 10, 14, 21, 28)])


if __name__ == "__main__":
    asyncio.run(main())