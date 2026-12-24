"""Bước 14c: verify HTTP transport sống và trả đúng 6 tool."""

import asyncio
import os
import socket
import subprocess
import sys
import time
from pathlib import Path

BASE = Path(__file__).resolve().parent
PY = sys.executable
HOST, PORT = "127.0.0.1", 3690
URL = f"http://{HOST}:{PORT}/mcp"


def port_open(host: str, port: int) -> bool:
    with socket.socket() as s:
        s.settimeout(0.3)
        return s.connect_ex((host, port)) == 0


def wait_port(timeout: float = 15.0) -> bool:
    end = time.time() + timeout
    while time.time() < end:
        if port_open(HOST, PORT):
            return True
        time.sleep(0.3)
    return False


def import_client():
    """SDK v1.10+ dùng streamablehttp_client; v2 đổi tên thành streamable_http_client."""
    from mcp.client.streamable_http import streamablehttp_client  # noqa
    return streamablehttp_client


async def run_client():
    from mcp import ClientSession

    opener = import_client()
    async with opener(URL) as (read, write, _):
        async with ClientSession(read, write) as session:
            await session.initialize()

            tools = [t.name for t in (await session.list_tools()).tools]
            print(f"  {len(tools)} tool: {tools}")
            assert len(tools) == 6, f"Mong đợi 6 tool, nhận {len(tools)}"

            res = await session.call_tool("gsc_list_properties", {})
            print(f"  gsc_list_properties isError={res.isError}")
            print(f"  {res.content[0].text[:180]}")

            res = await session.call_tool(
                "gsc_search_performance",
                {"site_url": os.environ.get("GSC_SITE_URLS", "sc-domain:dlteam.io.vn"),
                 "days": 28, "limit": 5},
            )
            print(f"  gsc_search_performance isError={res.isError}")
            print(f"  {res.content[0].text[:120]}")


def main():
    if port_open(HOST, PORT):
        print(f"FAIL: port {PORT} đã bị chiếm. Tắt process đó trước.")
        sys.exit(1)

    print(f"1. Spawn server (GSC_TRANSPORT=http, port {PORT})")
    env = {**os.environ, "GSC_TRANSPORT": "http",
           "GSC_HTTP_HOST": "0.0.0.0", "GSC_HTTP_PORT": str(PORT)}
    proc = subprocess.Popen(
        [PY, str(BASE / "server_gsc.py")],
        env=env, cwd=str(BASE),
        stdout=subprocess.PIPE, stderr=subprocess.PIPE,
    )

    try:
        print("2. Chờ port mở ...", end=" ")
        if not wait_port():
            print("FAIL")
            out, err = proc.communicate(timeout=3)
            print("\n--- stderr ---")
            print(err.decode("utf-8", "replace")[-2000:])
            sys.exit(1)
        print("ok")

        print("3. Kiểm tra endpoint HTTP bằng socket")
        print(f"   {URL} reachable")

        print("4. MCP client qua HTTP")
        asyncio.run(run_client())

        print("\n=== PASS ===")
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            proc.kill()
        print("Server đã dừng")


if __name__ == "__main__":
    main()