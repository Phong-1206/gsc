"""Bước 1: chứng minh credential OAuth + quyền đọc GSC hoạt động.
Không dùng MCP. Không dùng model. Chỉ gọi API và in kết quả."""

import os
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

from dotenv import load_dotenv
from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow
from googleapiclient.discovery import build

BASE_DIR = Path(__file__).resolve().parent
load_dotenv(BASE_DIR / ".env")

CLIENT_SECRET = BASE_DIR / "client_secret.json"
TOKEN_FILE = BASE_DIR / "token.json"
SCOPE = ["https://www.googleapis.com/auth/webmasters.readonly"]


def get_credentials():
    """Lần đầu mở browser để bạn đồng ý. Sau đó dùng lại token.json."""
    creds = None
    if TOKEN_FILE.exists():
        creds = Credentials.from_authorized_user_file(str(TOKEN_FILE), SCOPE)

    if not creds or not creds.valid:
        if creds and creds.expired and creds.refresh_token:
            creds.refresh(Request())          # tự gia hạn, không cần browser
        else:
            flow = InstalledAppFlow.from_client_secrets_file(str(CLIENT_SECRET), SCOPE)
            creds = flow.run_local_server(port=0)   # mở browser 1 lần
        TOKEN_FILE.write_text(creds.to_json(), encoding="utf-8")
    return creds


def main() -> None:
    print("[1/4] Đọc credential ...", end=" ")
    creds = get_credentials()
    print("ok")

    service = build("searchconsole", "v1", credentials=creds)

    print("[2/4] sites.list ...", end=" ")
    sites = service.sites().list().execute().get("siteEntry", [])
    if not sites:
        print("0 property")
        print("\nDỪNG: tài khoản bạn đăng nhập không có property nào trong GSC.")
        return
    print(f"{len(sites)} property")
    for s in sites:
        print(f"      - {s['siteUrl']}   ({s.get('permissionLevel', '?')})")

    site_url = os.environ.get("GSC_SITE_URL") or sites[0]["siteUrl"]
    print(f"\n[3/4] searchanalytics.query (28 ngày, giờ Pacific) ...", end=" ")

    tz = ZoneInfo("America/Los_Angeles")
    end = datetime.now(tz).date() - timedelta(days=3)   # dữ liệu GSC trễ 2-3 ngày
    start = end - timedelta(days=27)

    body = {
        "startDate": start.isoformat(),
        "endDate": end.isoformat(),
        "dimensions": ["query"],
        "rowLimit": 10,
    }
    resp = service.searchanalytics().query(siteUrl=site_url, body=body).execute()
    rows = resp.get("rows", [])
    print(f"ok  ({len(rows)} rows)")
    print(f"      property: {site_url}")
    print(f"      khoảng:   {start} → {end}")

    if not rows:
        print("\nKhông có rows. Có thể property mới, ít traffic, hoặc khoảng ngày quá hẹp.")
        return

    print("\n[4/4] Top 10 query theo clicks")
    print(f"{'#':>2}  {'query':<38} {'clicks':>7} {'impr':>8} {'ctr':>6} {'pos':>6}")
    for i, r in enumerate(rows, 1):
        q = (r["keys"][0] or "")[:38]
        print(
            f"{i:>2}  {q:<38} {int(r['clicks']):>7} {int(r['impressions']):>8} "
            f"{r['ctr']*100:>5.1f}% {r['position']:>6.1f}"
        )


if __name__ == "__main__":
    main()