import json
from pathlib import Path

from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow
from googleapiclient.discovery import build
from mcp.server.fastmcp import FastMCP
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

mcp = FastMCP("gsc")

BASE_DIR = Path(__file__).resolve().parent
CLIENT_SECRET = BASE_DIR / "client_secret.json"
TOKEN_FILE = BASE_DIR / "token.json"
SCOPE = ["https://www.googleapis.com/auth/webmasters.readonly"]
GSC_TZ = ZoneInfo("America/Los_Angeles")

def get_service():
    """Tái dùng token.json đã tạo ở bước 1."""
    creds = None
    if TOKEN_FILE.exists():
        creds = Credentials.from_authorized_user_file(str(TOKEN_FILE), SCOPE)

    if not creds or not creds.valid:
        if creds and creds.expired and creds.refresh_token:
            creds.refresh(Request())
        else:
            flow = InstalledAppFlow.from_client_secrets_file(str(CLIENT_SECRET), SCOPE)
            creds = flow.run_local_server(port=0)
        TOKEN_FILE.write_text(creds.to_json(), encoding="utf-8")

    return build("searchconsole", "v1", credentials=creds)


@mcp.tool()
def gsc_list_properties() -> str:
    """Liệt kê các property Google Search Console mà tài khoản đang đăng nhập có quyền truy cập.

    Dùng khi: cần biết có những property nào, hoặc cần lấy giá trị site_url
    chính xác trước khi gọi các tool khác.
    Trả về: JSON array, mỗi phần tử gồm site_url và permission.
    """
    service = get_service()
    sites = service.sites().list().execute().get("siteEntry", [])
    data = [
        {"site_url": s["siteUrl"], "permission": s.get("permissionLevel")}
        for s in sites
    ]
    return json.dumps(data, ensure_ascii=False, indent=2)

@mcp.tool()
def gsc_search_performance(
    site_url: str,
    days: int = 28,
    dimension: str = "query",
    limit: int = 10,
) -> str:
    """Lấy số liệu hiệu suất tìm kiếm (clicks, impressions, CTR, position) từ Google Search Console.

    Dùng khi: người dùng hỏi về từ khoá, trang, quốc gia hoặc thiết bị nào mang
    traffic, hoặc hỏi số click/impression trong một khoảng thời gian.
    Không dùng khi: cần danh sách property (dùng gsc_list_properties).

    Tham số:
      site_url  — chuỗi property chính xác từ gsc_list_properties, ví dụ "sc-domain:example.com"
      days      — số ngày gần nhất cần lấy, tính lùi từ hôm nay
      dimension — nhóm theo "query", "page", "country", "device" hoặc "date"
      limit     — số dòng tối đa trả về
    
    Quan trọng: nếu số dòng trả về ÍT HƠN limit, nghĩa là đã hết dữ liệu
    cho khoảng ngày đó. KHÔNG tăng limit để lấy thêm, và KHÔNG gọi lại
    cùng tham số. Nếu rows rỗng, property không có traffic trong khoảng đó.
      
    Trả về: JSON array, mỗi phần tử gồm key, clicks, impressions, ctr, position.
    Lưu ý: dữ liệu GSC trễ 2-3 ngày, nên khoảng ngày tự động lùi 3 ngày.
    """
    end = datetime.now(GSC_TZ).date() - timedelta(days=3)
    start = end - timedelta(days=days - 1)

    body = {
        "startDate": start.isoformat(),
        "endDate": end.isoformat(),
        "dimensions": [dimension],
        "rowLimit": limit,
    }

    service = get_service()
    resp = service.searchanalytics().query(siteUrl=site_url, body=body).execute()
    rows = [
        {
            "key": r["keys"][0],
            "clicks": int(r["clicks"]),
            "impressions": int(r["impressions"]),
            "ctr": round(r["ctr"] * 100, 2),
            "position": round(r["position"], 1),
        }
        for r in resp.get("rows", [])
    ]
    return json.dumps(
        {"site_url": site_url, "from": start.isoformat(), "to": end.isoformat(), "rows": rows},
        ensure_ascii=False,
        indent=2,
    )


if __name__ == "__main__":
    mcp.run()