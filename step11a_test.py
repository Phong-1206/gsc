"""Bước 11a: verify logging ra stderr, stdout vẫn sạch, schema không đổi."""

import asyncio
import json
import os
import sys
from pathlib import Path

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

SITE = "sc-domain:dlteam.io.vn"
LOG_FILE = Path(__file__).with_name("gsc_audit.log")


async def main():
    if LOG_FILE.exists():
        LOG_FILE.unlink()

    params = StdioServerParameters(
        command=sys.executable,
        args=[str(Path(__file__).with_name("server_gsc.py"))],
        env={**os.environ,
             "GSC_LOG_LEVEL": "INFO",
             "GSC_LOG_FILE": str(LOG_FILE)},
    )

    async with stdio_client(params) as (r, w):
        async with ClientSession(r, w) as s:
            await s.initialize()

            # 1. schema phải NGUYÊN VẸN sau khi bọc decorator
            print("=== schema sau khi thêm @audit ===")
            for t in (await s.list_tools()).tools:
                props = list(t.inputSchema.get("properties", {}))
                print(f"  {t.name:<26} {len(props)} param: {props}")
            print("  → nếu param bị mất, decorator làm hỏng signature")

            # 2. gọi thành công
            print("\n=== tool chạy OK ===")
            res = await s.call_tool("gsc_search_performance",
                                    {"site_url": SITE, "days": 28, "limit": 5})
            print("isError:", res.isError)

            # 3. gọi lỗi (allowlist)
            print("\n=== tool chạy LỖI ===")
            res = await s.call_tool("gsc_search_performance",
                                    {"site_url": "sc-domain:example.com"})
            print("isError:", res.isError)

    print("\n=== nội dung GSC_LOG_FILE ===")
    print(LOG_FILE.read_text(encoding="utf-8"))


if __name__ == "__main__":
    asyncio.run(main())