"""Preflight: kiểm tra mọi thứ agent cần, mô phỏng cách agent spawn server."""

import asyncio
import os
import sys
import tempfile
from pathlib import Path

BASE = Path(__file__).resolve().parent
PY = BASE / ".venv" / "Scripts" / "python.exe"
if not PY.exists():
    PY = BASE / ".venv" / "bin" / "python"
SERVER = BASE / "server_gsc.py"


def check_files():
    print("=== 1. File bắt buộc ===")
    ok = True
    for name in ("client_secret.json", "token.json", ".env", "server_gsc.py",
                 "gsc_client.py", "gsc_derived.py"):
        p = BASE / name
        exists = p.exists()
        ok = ok and exists
        print(f"  {'OK  ' if exists else 'THIẾU'} {name}")
    return ok


def check_env():
    print("\n=== 2. Biến môi trường ===")
    from dotenv import load_dotenv
    load_dotenv(BASE / ".env", override=True)
    urls = os.environ.get("GSC_SITE_URLS", "").strip()
    if not urls:
        print("  CẢNH BÁO: GSC_SITE_URLS trống → allowlist TẮT")
        print("           Agent sẽ chạm được MỌI property tài khoản có quyền.")
        return False
    print(f"  OK  GSC_SITE_URLS = {urls}")
    for k in ("GSC_CACHE_TTL", "GSC_RATE_MAX_CALLS", "GSC_LOG_LEVEL"):
        print(f"      {k} = {os.environ.get(k, '(mặc định)')}")
    return True


async def check_agent_spawn():
    """Spawn server từ thư mục KHÁC — mô phỏng đúng cách agent chạy."""
    from mcp import ClientSession, StdioServerParameters
    from mcp.client.stdio import stdio_client

    print("\n=== 3. Spawn server từ thư mục khác (như agent) ===")
    tmp = tempfile.gettempdir()
    print(f"  cwd giả lập: {tmp}")

    params = StdioServerParameters(
        command=str(PY),
        args=[str(SERVER)],
        cwd=str(BASE),   # agent thật sẽ không set cwd → xem mục 3b
    )

    async with stdio_client(params) as (r, w):
        async with ClientSession(r, w) as s:
            await s.initialize()
            tools = [t.name for t in (await s.list_tools()).tools]
            print(f"  OK  {len(tools)} tool: {tools}")

            res = await s.call_tool("gsc_list_properties", {})
            print(f"  OK  gsc_list_properties isError={res.isError}")
            print(f"      {res.content[0].text[:200]}")
    return True


async def check_no_cwd():
    """Spawn KHÔNG set cwd — trường hợp thật của agent."""
    from mcp import ClientSession, StdioServerParameters
    from mcp.client.stdio import stdio_client

    print("\n=== 4. Spawn KHÔNG set cwd (đúng như agent) ===")
    params = StdioServerParameters(
        command=str(PY),
        args=[str(SERVER)],
    )
    try:
        async with stdio_client(params) as (r, w):
            async with ClientSession(r, w) as s:
                await s.initialize()
                tools = [t.name for t in (await s.list_tools()).tools]
                print(f"  OK  {len(tools)} tool — server tự tìm đúng thư mục")
                return True
    except Exception as e:
        print(f"  FAIL {type(e).__name__}: {str(e)[:200]}")
        print("       → Server phụ thuộc cwd. Phải sửa BASE_DIR dùng __file__.")
        return False


def print_config():
    print("\n=== 5. Dán vào config agent ===")
    print(f"  command = {PY}")
    print(f"  args    = {SERVER}")
    print(f"\n  JSON (Cursor / Claude Desktop):")
    print('  {')
    print('    "mcpServers": {')
    print('      "gsc": {')
    print(f'        "command": "{str(PY).replace(chr(92), chr(92)*2)}",')
    print(f'        "args": ["{str(SERVER).replace(chr(92), chr(92)*2)}"]')
    print('      }')
    print('    }')
    print('  }')


async def main():
    a = check_files()
    b = check_env()
    c = await check_agent_spawn()
    d = await check_no_cwd()
    print_config()

    print("\n" + "=" * 60)
    if a and b and c and d:
        print("SẴN SÀNG — cấu hình agent bằng block ở mục 5")
    else:
        print("CHƯA SẴN SÀNG — xem mục FAIL/CẢNH BÁO ở trên")


if __name__ == "__main__":
    asyncio.run(main())