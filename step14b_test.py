"""Verify reload mtime: sửa token.json khi process đang chạy → call sau dùng token mới."""

import os
import shutil
import time
from pathlib import Path

import gsc_client

TOKEN = gsc_client.TOKEN_FILE
BAK = TOKEN.with_suffix(".json.testbak")


def main():
    shutil.copy2(TOKEN, BAK)

    print("1. Load lần đầu")
    svc1 = gsc_client.get_service()
    m1 = gsc_client._mtime_loaded
    print(f"   service id={id(svc1)}  mtime_loaded={m1}")

    print("\n2. Gọi lại, không sửa file → phải trả CÙNG object")
    svc2 = gsc_client.get_service()
    same = svc2 is svc1
    print(f"   service id={id(svc2)}  same={same}")
    assert same, "Không đổi file mà lại rebuild!"

    print("\n3. Touch token.json (mô phỏng gsc_auth.py ghi token mới)")
    time.sleep(1.1)                    # đảm bảo mtime khác
    TOKEN.write_text(TOKEN.read_text(encoding="utf-8"), encoding="utf-8")
    m_new = TOKEN.stat().st_mtime
    print(f"   mtime mới = {m_new}")

    print("\n4. Gọi lại → phải REBUILD")
    svc3 = gsc_client.get_service()
    rebuilt = svc3 is not svc1
    print(f"   service id={id(svc3)}  rebuilt={rebuilt}")
    print(f"   mtime_loaded={gsc_client._mtime_loaded}")
    assert rebuilt, "Đã đổi file mà không rebuild!"
    assert gsc_client._mtime_loaded == m_new, "mtime_loaded không khớp file!"

    print("\n5. Gọi lại lần nữa → không rebuild")
    svc4 = gsc_client.get_service()
    assert svc4 is svc3, "Rebuild oan!"
    print("   OK")

    shutil.move(BAK, TOKEN)
    print("\n=== PASS — khôi phục token.json gốc ===")


if __name__ == "__main__":
    main()