"""gsc_auth.py — Lấy refresh_token cho GSC MCP Server.

CHẠY TRÊN HOST (cần browser). Không liên quan tới MCP server.
Ghi kết quả vào data/token.json — server tự reload qua mtime.
"""

import os
import shutil
import sys
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from google_auth_oauthlib.flow import Flow

BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = Path(os.environ.get("GSC_DATA_DIR", str(BASE_DIR / "data")))
CLIENT_SECRET = DATA_DIR / "client_secret.json"
TOKEN_FILE = DATA_DIR / "token.json"

SCOPES = ["https://www.googleapis.com/auth/webmasters.readonly"]
REDIRECT_URI = "http://localhost:8765/"
TIMEOUT_SEC = 600


def die(msg: str, code: int = 1) -> None:
    print(f"\nLỖI: {msg}\n", file=sys.stderr)
    sys.exit(code)


def check_setup() -> None:
    if not CLIENT_SECRET.exists():
        die(
            f"Không thấy '{CLIENT_SECRET}'.\n"
            "  Tải OAuth client (Desktop app) từ console.cloud.google.com"
            "\n  → Credentials → đổi tên thành client_secret.json → đặt vào data/"
        )
    if not os.access(DATA_DIR, os.W_OK):
        die(
            f"Không có quyền ghi vào '{DATA_DIR}'.\n"
            f"  Chạy: sudo chown -R $USER:$USER {DATA_DIR}"
        )


def split_pasted(pasted: str) -> tuple[str | None, str | None]:
    """Nhận URL callback đầy đủ, hoặc code trần."""
    s = pasted.strip().strip('"').strip("'")
    if not s:
        return None, None
    if s.startswith("http://") or s.startswith("https://"):
        q = parse_qs(urlparse(s).query)
        return q.get("code", [None])[0], q.get("state", [None])[0]
    return s, None


def main() -> None:
    check_setup()

    if TOKEN_FILE.exists():
        bak = TOKEN_FILE.with_suffix(".json.bak")
        shutil.copy2(TOKEN_FILE, bak)
        print(f"Đã backup token cũ → {bak.name}")

    flow = Flow.from_client_secrets_file(
        str(CLIENT_SECRET),
        scopes=SCOPES,
        redirect_uri=REDIRECT_URI,
    )

    auth_url, expected_state = flow.authorization_url(
        access_type="offline",     # BẮT BUỘC: xin refresh_token
        prompt="consent",          # BẮT BUỘC: ép Google trả refresh_token
        include_granted_scopes="true",
    )

    print("=" * 70)
    print("BƯỚC 1 — Mở URL này bằng bất kỳ trình duyệt nào (kể cả điện thoại):")
    print("=" * 70)
    print(f"\n{auth_url}\n")
    print("=" * 70)
    print("BƯỚC 2 — Đăng nhập và đồng ý quyền.")
    print("         Browser sẽ redirect tới http://localhost:8765/?code=...")
    print("         Trang báo 'không kết nối được' là BÌNH THƯỜNG.")
    print("BƯỚC 3 — Copy TOÀN BỘ URL trên thanh địa chỉ, dán vào đây.")
    print("=" * 70)
    print(f"(Chờ tối đa {TIMEOUT_SEC // 60} phút)\n")

    try:
        pasted = input("Dán URL callback (hoặc chỉ code): ").strip()
    except (EOFError, KeyboardInterrupt):
        die("Đã huỷ. Chạy lại script để lấy URL mới.")

    if not pasted:
        die("Không có input. Chạy lại script.")

    code, got_state = split_pasted(pasted)

    if not code:
        die("Không tìm thấy 'code' trong dữ liệu đã dán. Copy lại toàn bộ URL.")

    if got_state is None:
        print("\n! Không thấy 'state' — có thể bạn dán code trần. Vẫn tiếp tục.")
    elif got_state != expected_state:
        die(
            "State không khớp — URL này không phải từ lần đăng nhập hiện tại.\n"
            "  Chạy lại script và dùng đúng URL vừa in ra."
        )

    print("\nĐang đổi code lấy token ...", end=" ")
    try:
        flow.fetch_token(code=code)
    except Exception as e:
        die(f"Đổi code thất bại: {type(e).__name__}: {e}")

    creds = flow.credentials
    if not creds.refresh_token:
        die(
            "Google KHÔNG trả refresh_token.\n"
            "  Nguyên nhân: tài khoản đã cấp quyền trước đó mà không có prompt=consent.\n"
            "  Gợi ý: vào myaccount.google.com/permissions → xoá quyền của app → chạy lại."
        )

    TOKEN_FILE.write_text(creds.to_json(), encoding="utf-8")
    TOKEN_FILE.chmod(0o600)

    exp = creds.expiry
    if exp and exp.tzinfo is None:
        exp = exp.replace(tzinfo=timezone.utc)

    print("ok\n")
    print("=" * 70)
    print("THÀNH CÔNG")
    print("=" * 70)
    print(f"  File:           {TOKEN_FILE}")
    print(f"  Scopes:         {', '.join(creds.scopes or [])}")
    print(f"  refresh_token:  CÓ")
    print(f"  Access hết hạn: {exp.isoformat() if exp else '?'}")
    print("=" * 70)
    print("\nBước tiếp: KHÔNG cần restart server — nó tự reload qua mtime.")
    print("Kiểm tra:   python gsc_probe.py")
    print()


if __name__ == "__main__":
    main()