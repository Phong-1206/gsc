"""Bước 2: client trực tiếp, không dùng model. Chỉ để verify MCP server."""

import asyncio
import sys
from pathlib import Path

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client


async def main():
    params = StdioServerParameters(
        command=sys.executable,  # chính Python của venv đang chạy
        args=[str(Path(__file__).with_name("server_gsc.py"))],
    )

    async with stdio_client(params) as (read, write):
        async with ClientSession(read, write) as session:
            await session.initialize()

            tools = (await session.list_tools()).tools
            print("Tools:", [t.name for t in tools])
            print()

            result = await session.call_tool("gsc_list_properties", {})
            print("isError:", result.isError)
            print(result.content[0].text)


if __name__ == "__main__":
    asyncio.run(main())