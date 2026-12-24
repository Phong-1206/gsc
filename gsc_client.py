"""Lớp gọi Google Search Console API. Không biết gì về MCP."""

from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow
from googleapiclient.discovery import build
from googleapiclient.errors import HttpError
import os, sys
import time
import base64
import json

BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = Path(os.environ.get("GSC_DATA_DIR", str(BASE_DIR)))

CLIENT_SECRET = DATA_DIR / "client_secret.json"
TOKEN_FILE = DATA_DIR / "token.json"
SCOPE = ["https://www.googleapis.com/auth/webmasters.readonly"]

GSC_TZ = ZoneInfo("America/Los_Angeles")
DATA_LAG_DAYS = 3
TOKEN_LIFETIME_DAYS = int(os.environ.get("GSC_REFRESH_TOKEN_LIFETIME_DAYS", "7"))


_service = None
_cache: dict[str, tuple[float, object]] = {}
_call_log: list[float] = []
_mtime_loaded: float | None = None     # biến module-level mới

def _cache_ttl() -> int:
    """0 = tắt cache."""
    return int(os.environ.get("GSC_CACHE_TTL", "900"))


def _cached(key: str, producer):
    """Trả (value, cache_info). producer() chỉ chạy khi miss."""
    ttl = _cache_ttl()
    if ttl > 0:
        item = _cache.get(key)
        if item:
            ts, value = item
            age = int(time.time() - ts)
            if age <= ttl:
                return value, {"hit": True, "age_seconds": age, "ttl_seconds": ttl}
            _cache.pop(key, None)
    _check_rate_limit()
    value = producer()
    if ttl > 0:
        _cache[key] = (time.time(), value)
    return value, {"hit": False, "age_seconds": 0, "ttl_seconds": ttl}




def _rate_limit_max() -> int:
    """Số API call tối đa mỗi cửa sổ. 0 = tắt."""
    return int(os.environ.get("GSC_RATE_MAX_CALLS", "30"))


def _rate_limit_window() -> int:
    return int(os.environ.get("GSC_RATE_WINDOW_SECONDS", "60"))


def _check_rate_limit() -> None:
    """Chặn nếu vượt N API call trong cửa sổ. Chỉ gọi khi cache MISS."""
    max_calls = _rate_limit_max()
    if max_calls <= 0:
        return

    window = _rate_limit_window()
    now = time.time()
    cutoff = now - window

    while _call_log and _call_log[0] < cutoff:
        _call_log.pop(0)

    if len(_call_log) >= max_calls:
        wait_s = int(_call_log[0] + window - now) + 1
        raise ValueError(
            f"Đã gọi Google API {len(_call_log)} lần trong {window} giây, "
            f"vượt giới hạn {max_calls}. "
            "Nguyên nhân: agent gọi tool lặp lại quá nhanh, có thể đang thử "
            "nhiều tham số liên tiếp hoặc bị lỗi lặp. "
            f"Gợi ý: chờ {wait_s} giây rồi thử lại; hoặc dùng tham số rộng hơn "
            "(days lớn hơn, limit lớn hơn) để lấy nhiều dữ liệu trong 1 lần gọi "
            "thay vì gọi nhiều lần hẹp."
        )

    _call_log.append(now)

def _save_token(creds, required: bool) -> None:
    """Ghi token.json. required=False → chỉ cảnh báo nếu không ghi được."""
    try:
        TOKEN_FILE.write_text(creds.to_json(), encoding="utf-8")
    except OSError as e:
        if required:
            raise OSError(
                f"Không ghi được token vào '{TOKEN_FILE}': {e}. "
                "Nguyên nhân: thư mục chứa token đang read-only. "
                "Gợi ý: mount thư mục data với quyền ghi, hoặc đặt "
                "GSC_DATA_DIR trỏ tới thư mục ghi được."
            ) from None
        sys.stderr.write(
            f"[gsc] Không ghi được token (read-only): {e}. "
            "Vẫn tiếp tục với access token trong RAM.\n"
        )

def get_service():
    """Tạo service một lần, các lần sau dùng lại."""
    global _service, _mtime_loaded
    mtime_now = TOKEN_FILE.stat().st_mtime

    if _service is not None and mtime_now == _mtime_loaded:
        return _service

    creds = None
    if TOKEN_FILE.exists():
        creds = Credentials.from_authorized_user_file(str(TOKEN_FILE), SCOPE)

    if not creds or not creds.valid:
        if creds and creds.expired and creds.refresh_token:
            creds.refresh(Request())
            _save_token(creds, required=False)   # refresh: không cần ghi
        else:
            raise RuntimeError(
                f"Không dùng được token: '{TOKEN_FILE}' thiếu refresh_token "
                "hoặc không hợp lệ. "
                "OAuth flow KHÔNG chạy được trong container (không có browser). "
                "Gợi ý: chạy 'python gsc_auth.py' trên HOST rồi copy token.json "
                "sang data/token.json, sau đó restart server."
            )
        # else:
        #     flow = InstalledAppFlow.from_client_secrets_file(str(CLIENT_SECRET), SCOPE)
        #     creds = flow.run_local_server(port=0)
        #     _save_token(creds, required=True)    # flow mới: phải ghi
        # TOKEN_FILE.write_text(creds.to_json(), encoding="utf-8")

    _service = build("searchconsole", "v1", credentials=creds)
    _mtime_loaded = TOKEN_FILE.stat().st_mtime   # đọc LẠI sau refresh
    return _service



def resolve_date_range(days: int, offset_periods: int = 0) -> tuple[date, date]:
    """offset_periods=0: kỳ hiện tại. offset_periods=1: kỳ trước liền kề."""
    end = datetime.now(GSC_TZ).date() - timedelta(days=DATA_LAG_DAYS + offset_periods * days)
    start = end - timedelta(days=days - 1)
    return start, end

def list_properties() -> list[dict]:
    try:
        sites = get_service().sites().list().execute().get("siteEntry", [])
    except HttpError as e:
        raise ValueError(_translate_http_error(e, "(sites.list)")) from None
    return [
        {"site_url": s["siteUrl"], "permission": s.get("permissionLevel")}
        for s in sites
    ]


def _translate_http_error(e: HttpError, site_url: str) -> str:
    """Dịch lỗi Google API thành message 3 câu: chuyện gì / vì sao / làm gì tiếp."""
    status = e.resp.status
    low = str(e).lower()          # str(e) luôn chứa message Google trả về

    if status == 403 and ("do not own this site" in low or "not part of this property" in low):
        return (
            f"Không inspect được URL này cho '{site_url}': Google trả 403. "
            "Nguyên nhân: URL không thuộc property đang truy vấn "
            "(sai domain, sai subdomain, hoặc property khác). "
            "Gợi ý: URL phải nằm trong property — với Domain property thì mọi "
            "subdomain đều hợp lệ; với URL-prefix thì phải đúng prefix. "
            "Dùng gsc_search_performance(dimension='page') để lấy URL thật."
        )
    if status == 403 and "sufficient permission" in low:
        return (
            f"Không đọc được '{site_url}': Google trả 403 (không đủ quyền). "
            "Nguyên nhân: property KHÔNG tồn tại, hoặc tài khoản chưa được add vào property đó. "
            "Google cố ý trả 403 thay vì 404 để không tiết lộ property nào đang tồn tại. "
            "Gợi ý: gọi gsc_list_properties để lấy chuỗi site_url chính xác trong danh sách."
        )
    if status == 403 and "has not been used" in low:
        return (
            "Không gọi được Search Console API: API chưa được bật trong Google Cloud project. "
            "Gợi ý: bật tại console.cloud.google.com/apis/library/searchconsole.googleapis.com."
        )
    if status == 403 and "scope" in low:
        return (
            "Không đủ scope: token thiếu quyền webmasters.readonly. "
            "Gợi ý: xoá token.json rồi chạy lại để đăng nhập lại."
        )
    if status == 429 or "quota" in low:
        return (
            f"Vượt quota Search Console API khi truy vấn '{site_url}'. "
            "Nguyên nhân: quá nhiều query, hoặc group/filter theo cả page và query (loại đắt nhất), "
            "hoặc khoảng ngày quá dài. "
            "Gợi ý: chờ 15 phút; giảm days, giảm dimension, hoặc bỏ filter page/query."
        )
    if status == 400:
        return (
            f"Yêu cầu không hợp lệ cho '{site_url}'. "
            "Nguyên nhân thường gặp: site_url sai format (URL-prefix cần '/' cuối), "
            "hoặc tổ hợp dimension/filter không được phép. "
            "Gợi ý: gọi gsc_list_properties để lấy site_url đúng."
        )
    if "not a submitted or a known sitemap" in low:
        return (
            "Sitemap này không tồn tại hoặc chưa được submit cho property. "
            "Nguyên nhân: đường dẫn sitemap sai, hoặc sitemap chưa từng được gửi lên GSC. "
            "Gợi ý: gọi gsc_list_sitemaps để xem các sitemap đã submit và dùng đúng path."
        )
    if status == 404:
        return (
            f"Không tìm thấy property '{site_url}'. "
            "Gợi ý: gọi gsc_list_properties để xem danh sách property thật."
        )
    return (
        f"Google API trả lỗi {status} cho '{site_url}'. "
        f"Chi tiết: {str(e)[:200]}. "
        "Gợi ý: gọi gsc_list_properties để xác nhận property."
    )


def search_performance(
    site_url: str,
    days: int = 28,
    dimension: str = "query",
    limit: int = 10,
    start_row: int = 0,
    offset_periods: int = 0,
) -> dict:
    key = f"sp|{site_url}|{days}|{dimension}|{limit}|{start_row}|{offset_periods}"

    def fetch():
        start, end = resolve_date_range(days, offset_periods)
        body = {
            "startDate": start.isoformat(),
            "endDate": end.isoformat(),
            "dimensions": [dimension],
            "rowLimit": limit,
            "startRow": start_row,
        }
        try:
            resp = (
                get_service()
                .searchanalytics()
                .query(siteUrl=site_url, body=body)
                .execute()
            )
        except HttpError as e:
            raise ValueError(_translate_http_error(e, site_url)) from None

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
        next_start_row = start_row + len(rows) if len(rows) == limit else None
        return {
            "site_url": site_url,
            "from": start.isoformat(),
            "to": end.isoformat(),
            "start_row": start_row,
            "rows": rows,
            "next_start_row": next_start_row,
        }

    data, cinfo = _cached(key, fetch)
    return {**data, "_cache": cinfo}

def inspect_url(
    inspection_url: str,
    site_url: str,
    language_code: str = "en-US",
) -> dict:
    key = f"iu|{site_url}|{inspection_url}|{language_code}"

    def fetch():
        body = {
            "inspectionUrl": inspection_url,
            "siteUrl": site_url,
            "languageCode": language_code,
        }
        try:
            raw = (
                get_service()
                .urlInspection()
                .index()
                .inspect(body=body)
                .execute()
            )
        except HttpError as e:
            raise ValueError(_translate_http_error(e, site_url)) from None

        idx = raw.get("inspectionResult", {}).get("indexStatusResult", {})
        return {
            "url": inspection_url,
            "site_url": site_url,
            "verdict": idx.get("verdict"),
            "coverage_state": idx.get("coverageState"),
            "robots_txt_state": idx.get("robotsTxtState"),
            "indexing_state": idx.get("indexingState"),
            "page_fetch_state": idx.get("pageFetchState"),
            "last_crawl_time": idx.get("lastCrawlTime"),
            "google_canonical": idx.get("googleCanonical"),
            "user_canonical": idx.get("userCanonical"),
            "crawled_as": idx.get("crawledAs"),
            "sitemaps": idx.get("sitemap", []),
            "inspection_link": raw.get("inspectionResult", {}).get("inspectionResultLink"),
        }

    data, cinfo = _cached(key, fetch)
    return {**data, "_cache": cinfo}

def list_sitemaps(site_url: str) -> dict:
    """Danh sách sitemap đã submit cho property."""
    try:
        raw = get_service().sitemaps().list(siteUrl=site_url).execute()
    except HttpError as e:
        raise ValueError(_translate_http_error(e, site_url)) from None

    sitemaps = []
    for s in raw.get("sitemap", []):
        contents = [
            {
                "type": c.get("type"),
                "submitted": int(c.get("submitted", 0)),
                "indexed": int(c.get("indexed", 0)),
            }
            for c in s.get("contents", [])
        ]
        sitemaps.append({
            "path": s.get("path"),
            "type": s.get("type"),
            "is_index": bool(s.get("isSitemapsIndex")),
            "is_pending": bool(s.get("isPending")),
            "last_submitted": s.get("lastSubmitted"),
            "last_downloaded": s.get("lastDownloaded"),
            # GSC trả string, normalize sang int để model so sánh được
            "errors": int(s.get("errors", 0)),
            "warnings": int(s.get("warnings", 0)),
            "contents": contents,
            "has_problem": int(s.get("errors", 0)) > 0 or int(s.get("warnings", 0)) > 0,
        })

    return {
        "site_url": site_url,
        "count": len(sitemaps),
        "sitemaps": sitemaps,
    }


def health() -> dict:
    """Trạng thái server. Không gọi Google API. Dùng cho GET /health."""
    now = datetime.now(timezone.utc)
    warnings: list[str] = []

    # ── token ──
    token: dict = {"path": str(TOKEN_FILE), "exists": TOKEN_FILE.exists()}

    if token["exists"]:
        try:
            mtime = datetime.fromtimestamp(TOKEN_FILE.stat().st_mtime, tz=timezone.utc)
            token["file_mtime"] = mtime.isoformat()
            token["hours_since_auth"] = round((now - mtime).total_seconds() / 3600, 1)

            data = json.loads(TOKEN_FILE.read_text(encoding="utf-8"))
            token["has_refresh_token"] = bool(data.get("refresh_token"))
            token["scopes"] = data.get("scopes", [])

            exp_raw = data.get("expiry")
            if exp_raw:
                try:
                    exp = datetime.fromisoformat(str(exp_raw).replace("Z", "+00:00"))
                    if exp.tzinfo is None:
                        exp = exp.replace(tzinfo=timezone.utc)
                    delta_s = (exp - now).total_seconds()
                    token["access_expires_at"] = exp.isoformat()
                    token["access_expires_in_seconds"] = int(delta_s)
                    token["access_expired"] = delta_s <= 0
                except ValueError:
                    token["access_expires_at"] = None
                    token["access_expires_in_seconds"] = None

            if TOKEN_LIFETIME_DAYS > 0:
                est = mtime + timedelta(days=TOKEN_LIFETIME_DAYS)
                left_h = (est - now).total_seconds() / 3600
                token["refresh_expires_at_estimate"] = est.isoformat()
                token["refresh_expires_in_hours_estimate"] = round(left_h, 1)
                token["refresh_expiry_is_estimate"] = True
                token["refresh_expiry_note"] = (
                    f"ƯỚC LƯỢNG: mtime + {TOKEN_LIFETIME_DAYS} ngày (app Testing). "
                    "Google không công bố hạn refresh_token."
                )
                if left_h <= 0:
                    warnings.append("refresh token có thể ĐÃ HẾT HẠN — chạy gsc_auth.py")
                elif left_h <= 24:
                    warnings.append(
                        f"refresh token sắp hết hạn (~{left_h:.0f}h) — chạy gsc_auth.py"
                    )

            if not token["has_refresh_token"]:
                warnings.append("token.json KHÔNG có refresh_token — chạy gsc_auth.py")

        except (OSError, json.JSONDecodeError) as e:
            token["error"] = f"{type(e).__name__}: {e}"
            warnings.append(f"Không đọc được token.json: {e}")
    else:
        warnings.append("token.json KHÔNG tồn tại — chạy gsc_auth.py")

    # ── sites ──
    raw = os.environ.get("GSC_SITE_URLS", "").strip()
    sites = [s.strip() for s in raw.split(",") if s.strip()]
    if not sites:
        warnings.append("GSC_SITE_URLS trống — allowlist TẮT, agent chạm được mọi property")

    # ── cache / rate ──
    ttl = _cache_ttl()
    max_calls = _rate_limit_max()
    window = _rate_limit_window()
    cutoff = now.timestamp() - window

    return {
        "status": "ok" if not warnings else "warning",
        "sites": sites,
        "token": token,
        "cache": {
            "enabled": ttl > 0,
            "entries": len(_cache),
            "ttl_seconds": ttl,
        },
        "rate": {
            "enabled": max_calls > 0,
            "used_in_window": sum(1 for t in _call_log if t >= cutoff),
            "limit": max_calls,
            "window_seconds": window,
        },
        "warnings": warnings,
    }