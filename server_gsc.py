"""Bước 5: schema cứng + allowlist."""

import json
import os
from typing import Annotated, Literal

from mcp.server.fastmcp import FastMCP
from mcp.types import ToolAnnotations
from pydantic import Field

import gsc_client
import base64
import gsc_derived
import functools
import logging
import os
import sys
import time
import inspect



# ── Logging: LUÔN ra stderr, KHÔNG BAO GIỜ ra stdout ──
log = logging.getLogger("gsc")
log.setLevel(os.environ.get("GSC_LOG_LEVEL", "INFO"))
log.propagate = False

if not log.handlers:
    _fmt = logging.Formatter("%(asctime)s %(levelname)s %(message)s")
    _h = logging.StreamHandler(sys.stderr)
    _h.setFormatter(_fmt)
    log.addHandler(_h)

    _log_file = os.environ.get("GSC_LOG_FILE")
    if _log_file:
        _fh = logging.FileHandler(_log_file, encoding="utf-8")
        _fh.setFormatter(_fmt)
        log.addHandler(_fh)


def audit(tool_name: str):
    """Ghi log mỗi lần tool chạy: thời gian, kích thước, lỗi. Không log nội dung."""
    def deco(fn):
        @functools.wraps(fn)
        def wrapper(*args, **kwargs):
            t0 = time.perf_counter()
            try:
                result = fn(*args, **kwargs)
            except Exception as e:
                log.warning(
                    "tool=%s ms=%d ok=False err=%s site_url=%s",
                    tool_name,
                    int((time.perf_counter() - t0) * 1000),
                    type(e).__name__,
                    kwargs.get("site_url", "-"),
                )
                raise
            log.info(
                "tool=%s ms=%d bytes=%d ok=True args=%s site_url=%s",
                tool_name,
                int((time.perf_counter() - t0) * 1000),
                len(result) if isinstance(result, str)
                else len(json.dumps(result, ensure_ascii=False)),
                ",".join(sorted(kwargs)) or "-",
                kwargs.get("site_url", "-"),
            )
            return result
        return wrapper
    return deco

### Thêm Logging + Audit trước mcp = FastMCP("gsc")

mcp = FastMCP("gsc")

_allowed_cache: list[str] | None = None

MAX_CONTENT_CHARS = int(os.environ.get("GSC_MAX_CONTENT_CHARS", "12000"))
DERIVED_FETCH_LIMIT = 500

# ── Transport: stdio (mặc định) hoặc http ──
TRANSPORT = os.environ.get("GSC_TRANSPORT", "stdio").strip().lower()
HTTP_HOST = os.environ.get("GSC_HTTP_HOST", "0.0.0.0").strip()
HTTP_PORT = int(os.environ.get("GSC_HTTP_PORT", "3690"))
HTTP_PATH = os.environ.get("GSC_HTTP_PATH", "/mcp").strip()

def _make_mcp() -> FastMCP:
    """Tạo FastMCP, chỉ set host/port khi transport=http (giữ stdio y nguyên)."""
    if TRANSPORT != "http":
        return FastMCP("gsc")

    want = {"host": HTTP_HOST, "port": HTTP_PORT, "streamable_http_path": HTTP_PATH}
    sig = inspect.signature(FastMCP.__init__)
    kwargs = {k: v for k, v in want.items() if k in sig.parameters}

    obj = FastMCP("gsc", **kwargs) if kwargs else FastMCP("gsc")

    # Fallback: version cũ không nhận qua constructor → set qua .settings
    settings = getattr(obj, "settings", None)
    if settings is not None:
        for k, v in want.items():
            if k not in kwargs and hasattr(settings, k):
                setattr(settings, k, v)

    return obj
mcp = _make_mcp()


def _banner() -> None:
    """In thông tin khởi động ra STDERR — stdout là kênh JSON-RPC."""
    w = sys.stderr.write

    sites = os.environ.get("GSC_SITE_URLS", "").strip() or "(trống = allowlist TẮT)"

    try:
        age_h = (time.time() - gsc_client.TOKEN_FILE.stat().st_mtime) / 3600
        token_info = f"{gsc_client.TOKEN_FILE} ({age_h:.1f}h tuổi)"
    except OSError:
        token_info = f"{gsc_client.TOKEN_FILE} (KHÔNG TÌM THẤY — chạy gsc_auth.py)"

    w("\n" + "=" * 68 + "\n")
    w(f"[gsc] transport : {TRANSPORT}\n")
    if TRANSPORT == "http":
        w(f"[gsc] endpoint  : http://127.0.0.1:{HTTP_PORT}{HTTP_PATH}\n")
        w(f"[gsc] bind      : {HTTP_HOST}:{HTTP_PORT}\n")
    w(f"[gsc] sites     : {sites}\n")
    w(f"[gsc] tools     : {len(mcp._tool_manager._tools)}\n")
    w(f"[gsc] token     : {token_info}\n")
    w(f"[gsc] cache     : TTL {os.environ.get('GSC_CACHE_TTL', '900')}s\n")
    w(
        f"[gsc] rate      : {os.environ.get('GSC_RATE_MAX_CALLS', '30')} "
        f"/ {os.environ.get('GSC_RATE_WINDOW_SECONDS', '60')}s\n"
    )

    if not os.environ.get("GSC_SITE_URLS", "").strip():
        w("\n[gsc] CẢNH BÁO: GSC_SITE_URLS trống → agent chạm được MỌI property\n")
        w("      mà tài khoản có quyền. Rất nguy hiểm với HTTP transport.\n")

    w("=" * 68 + "\n\n")


def allowed_sites() -> list[str]:
    """Property được phép truy vấn. Cache để không gọi sites.list mỗi lần."""
    global _allowed_cache
    if _allowed_cache is None:
        raw = os.environ.get("GSC_SITE_URLS", "").strip()
        if raw:
            _allowed_cache = [s.strip() for s in raw.split(",") if s.strip()]
        else:
            _allowed_cache = [p["site_url"] for p in gsc_client.list_properties()]
    return _allowed_cache


def check_site(site_url: str) -> None:
    allowed = allowed_sites()
    if site_url not in allowed:
        raise ValueError(
            f"Property '{site_url}' không nằm trong allowlist. "
            f"Property được phép: {', '.join(allowed)}. "
            f"Dùng đúng chuỗi site_url ở trên, không thêm/bớt dấu '/'."
        )


@mcp.tool(annotations=ToolAnnotations(readOnlyHint=True))
@audit("gsc_list_properties")
def gsc_list_properties() -> str:
    """Liệt kê các property Google Search Console mà tài khoản đang đăng nhập có quyền truy cập.
    
    Tool này CHỈ trả danh sách property (tên site + quyền). 

    Dùng khi: cần biết có những property nào, hoặc cần lấy giá trị site_url
    chính xác trước khi gọi các tool khác.
    Trả về: JSON array gồm site_url và permission.

    KHÔNG dùng khi: hỏi về một trang/URL CỤ THỂ bên trong property
    (ví dụ "trang nào có nhiều click nhất") — dùng gsc_search_performance
    với dimension="page". Tool này chỉ trả DANH SÁCH property, không trả
    trang nào bên trong.

    KHÔNG dùng để bắt đầu một tác vụ khác, KHÔNG dùng khi đã biết site_url.
    Nếu đã biết property cần làm việc, gọi thẳng tool cần thiết.
    """
    sites = gsc_client.list_properties()
    allowed = allowed_sites()
    data = [{**s, "allowed": s["site_url"] in allowed} for s in sites]
    return json.dumps(data, ensure_ascii=False, indent=2)


@mcp.tool(annotations=ToolAnnotations(readOnlyHint=True))
@audit("gsc_search_performance")
def gsc_search_performance(
    site_url: Annotated[str, Field(
        description="Chuỗi property CHÍNH XÁC từ gsc_list_properties, có allowed=true. "
                    "Ví dụ 'sc-domain:example.com'. Không tự đoán, không thêm/bớt dấu '/'.")],
    days: Annotated[int, Field(
        ge=1, le=480,
        description="Số ngày lùi từ hôm nay (không phải khoảng ngày tuyệt đối). "
                    "Quy đổi: 'tuần' = 7, 'tháng' / '30 ngày' = 30, "
                    "'quý' = 90, '6 tháng' = 180. "
                    "480 = 16 tháng, giới hạn lịch sử của GSC.")] = 28,
    dimension: Literal["query", "page", "country", "device", "date"] = "query",
    limit: Annotated[int, Field(
        ge=1, le=200,
        description="Số dòng mỗi trang, từ 1 đến 200. Mặc định 10.")] = 10,
    cursor: Annotated[str | None, Field(
        description="Lấy từ next_cursor của lần gọi trước. Bỏ trống để lấy trang đầu.")] = None,
) -> dict:
    """Lấy số liệu hiệu suất tìm kiếm (clicks, impressions, CTR, position) từ Google Search Console.

    Dùng khi: người dùng hỏi về từ khoá, trang, quốc gia hoặc thiết bị nào mang
    traffic, hoặc hỏi số click/impression trong một khoảng thời gian.
    Không dùng khi: cần danh sách property (dùng gsc_list_properties).

    Phân trang: nếu kết quả có next_cursor khác null, truyền lại vào cursor
    để lấy trang tiếp. Dừng khi next_cursor là null.

    Quan trọng: nếu số dòng trả về ÍT HƠN limit, đã hết dữ liệu. KHÔNG tăng
    limit để lấy thêm, KHÔNG gọi lại cùng tham số.

    Lưu ý: dữ liệu GSC trễ 2-3 ngày nên khoảng ngày tự động lùi 3 ngày.
    
    Response có field _cache: hit=true nghĩa là kết quả lấy từ cache
    (age_seconds là tuổi cache, ttl_seconds là hạn). Dữ liệu GSC trễ 3 ngày
    nên cache 15 phút không ảnh hưởng độ chính xác. Không cần gọi lại
    chỉ vì hit=true.
    """
    check_site(site_url)
    start_row = decode_cursor(cursor) if cursor else 0

    data = gsc_client.search_performance(site_url, days, dimension, limit, start_row)
    api_next_row = data.pop("next_start_row")

    result = trim_rows({**data, "next_cursor": None})

    if result["truncated"]:
        # còn dòng chưa gửi → cursor tiến theo số dòng ĐÃ gửi, không nhảy cóc
        next_row = start_row + len(result["rows"])
    else:
        next_row = api_next_row

    result["next_cursor"] = encode_cursor(next_row) if next_row is not None else None
    return result

@mcp.tool(annotations=ToolAnnotations(readOnlyHint=True))
@audit("gsc_inspect_url")
def gsc_inspect_url(
    site_url: Annotated[str, Field(
        description="Chuỗi property CHÍNH XÁC từ gsc_list_properties, có allowed=true. "
                    "Ví dụ 'sc-domain:example.com'.")],
    url: Annotated[str, Field(
        description="URL đầy đủ cần inspect, phải thuộc property ở site_url. "
                    "Ví dụ 'https://example.com/blog/bai-viet'. "
                    "Lấy URL thật từ gsc_search_performance với dimension='page'.")],
) -> str:
    """Kiểm tra trạng thái index của MỘT URL trong Google Search Console.

    Dùng khi: người dùng hỏi "URL này đã được index chưa", "vì sao trang này
    không lên Google", "Google crawl lần cuối khi nào", "canonical có đúng không".
    Không dùng khi: cần xem traffic/từ khoá của nhiều URL (dùng gsc_search_performance
    với dimension='page').

    Khác biệt quan trọng: tool này chỉ trả trạng thái của bản ĐANG TRONG INDEX
    của Google, không test được "live URL có indexable hay không".

    Quota: URL Inspection giới hạn 2000 request/ngày và 600/phút cho mỗi property.
    Chỉ gọi cho URL cụ thể người dùng quan tâm, KHÔNG gọi hàng loạt.

    Trả về: JSON gồm verdict (PASS/NEUTRAL/FAIL/PARTIAL), coverage_state
    (ví dụ "Submitted and indexed"), robots_txt_state, last_crawl_time,
    google_canonical vs user_canonical, sitemaps chứa URL, và link mở GSC.
    """
    check_site(site_url)
    data = gsc_client.inspect_url(url, site_url)
    return json.dumps(data, ensure_ascii=False, indent=2)


@mcp.tool(annotations=ToolAnnotations(readOnlyHint=True))
@audit("gsc_list_sitemaps")
def gsc_list_sitemaps(
    site_url: Annotated[str, Field(
        description="Chuỗi property CHÍNH XÁC từ gsc_list_properties, có allowed=true. "
                    "Ví dụ 'sc-domain:example.com'.")],
) -> str:
    """Liệt kê các sitemap đã submit cho một property trong Google Search Console.

    Dùng khi: người dùng hỏi "đã submit sitemap nào", "sitemap có lỗi không",
    "Google phát hiện bao nhiêu URL trong sitemap", "sitemap tải lần cuối khi nào".
    Không dùng khi: cần trạng thái index của một URL cụ thể (dùng gsc_inspect_url).

    Trả về: JSON gồm count và sitemaps[], mỗi phần tử có:
      path            — URL sitemap đã submit
      type            — "sitemap" hoặc "index" (sitemap index chứa nhiều sitemap con)
      is_index        — true nếu là sitemap index
      is_pending      — true nếu Google chưa xử lý xong
      last_submitted  — thời điểm submit (ISO 8601 UTC)
      last_downloaded — lần cuối Google tải sitemap
      errors/warnings — số lỗi và cảnh báo Google báo cho sitemap này
      has_problem     — true nếu errors > 0 hoặc warnings > 0
      contents[]      — theo từng loại (web/image/video): submitted, indexed

    Lưu ý: submitted trong contents là số URL sitemap khai báo, KHÔNG phải
    số URL đã index. indexed = 0 không có nghĩa sitemap lỗi.

    Tool này read-only. Không có tool submit sitemap (cần scope ghi).
    """
    check_site(site_url)
    data = gsc_client.list_sitemaps(site_url)
    return json.dumps(data, ensure_ascii=False, indent=2)

@mcp.tool(annotations=ToolAnnotations(readOnlyHint=True))
@audit("gsc_striking_distance")
def gsc_striking_distance(
    site_url: Annotated[str, Field(
        description="Chuỗi property CHÍNH XÁC từ gsc_list_properties, có allowed=true.")],
    days: Annotated[int, Field(ge=1, le=480)] = 28,
    min_position: Annotated[float, Field(ge=1.0, le=100.0, description="Vị trí bắt đầu. Khi người dùng NÊU RÕ khoảng (vd '11 đến 20'), PHẢI set tường minh cả min_position và max_position, không dựa vào default.")] = 11.0,
    max_position: Annotated[float, Field(ge=1.0, le=100.0, description="Vị trí bắt đầu. Khi người dùng NÊU RÕ khoảng (vd '11 đến 20'), PHẢI set tường minh cả min_position và max_position, không dựa vào default.")] = 20.0,
    min_impressions: Annotated[int, Field(ge=0)] = 1,
    limit: Annotated[int, Field(ge=1, le=100)] = 20,
    sort_by: Literal["position", "impressions"] = "position",
) -> str:
    """Tìm query đang ở trang 2 (position 11-20) — cơ hội đẩy lên trang 1.

    Dùng khi: người dùng hỏi "từ khoá nào sắp lên top", "cơ hội tăng traffic",
    "query nào ở trang 2", "nên tối ưu từ khoá nào trước".
    Không dùng khi: cần danh sách top query theo click (dùng gsc_search_performance).

    Cách hoạt động: lấy tới 500 query có click cao nhất trong kỳ, rồi lọc
    theo position. Nếu property có >500 query, một số query position 11-20
    có thể không xuất hiện — giới hạn của API, không phải lỗi.

    Tham số:
      sort_by — "position" (mặc định): query gần trang 1 trước, việc dễ làm nhất.
                "impressions": query được thấy nhiều nhất trước, lợi nhất về traffic.
                Dùng "impressions" khi người dùng hỏi "nên tối ưu cái nào để
                tăng traffic nhiều nhất"; dùng "position" khi hỏi "cái nào sắp lên top".

    Trả về rỗng nghĩa là: không có query nào trong khoảng position đó.
    Đây là kết quả hợp lệ, KHÔNG phải lỗi. Đừng thử lại với tham số khác
    trừ khi người dùng muốn mở rộng khoảng position.

    Trả về: JSON gồm count, position_range, sort_by, rows[] với
    key/clicks/impressions/ctr/position.
    """
    check_site(site_url)
    data = gsc_client.search_performance(
        site_url, days=days, dimension="query", limit=DERIVED_FETCH_LIMIT
    )
    hits = gsc_derived.striking_distance(
        data["rows"], min_position, max_position, min_impressions, limit, sort_by
    )
    return json.dumps({
        "site_url": site_url,
        "from": data["from"],
        "to": data["to"],
        "position_range": [min_position, max_position],
        "sort_by": sort_by,
        "scanned_rows": len(data["rows"]),
        "count": len(hits),
        "rows": hits,
    }, ensure_ascii=False, indent=2)


@mcp.tool(annotations=ToolAnnotations(readOnlyHint=True))
@audit("gsc_striking_distance")
def gsc_compare_periods(
    site_url: Annotated[str, Field(
        description="Chuỗi property CHÍNH XÁC từ gsc_list_properties, có allowed=true.")],
    days: Annotated[int, Field(ge=1, le=240)] = 28,
    dimension: Literal["query", "page", "country", "device"] = "query",
    limit: Annotated[int, Field(ge=1, le=100)] = 20,
) -> str:
    """So sánh hiệu suất giữa 2 kỳ liền kề có cùng độ dài.

    Dùng khi: người dùng hỏi "tuần này so với tuần trước thế nào",
    "từ khoá nào tăng/giảm", "tại sao traffic giảm", "cái gì mới xuất hiện".
    Không dùng khi: chỉ cần số liệu 1 kỳ (dùng gsc_search_performance).

    Cách hoạt động: gọi API 2 lần — kỳ hiện tại và kỳ trước liền kề cùng độ dài.
    Ví dụ days=28: so 28 ngày gần nhất với 28 ngày trước đó.

    Trả về: summary (tổng click 2 kỳ, delta, % thay đổi, số key mới/mất)
    và items[] sắp xếp theo mức thay đổi click tuyệt đối giảm dần. Mỗi item có:
      status           — "new" (kỳ này mới có), "lost" (kỳ trước có, nay mất),
                         "changed" (có ở cả 2 kỳ)
      clicks_current/previous, click_delta, click_pct
      position_current/previous — là null nếu key không tồn tại ở kỳ đó
      position_delta   — null nếu thiếu 1 trong 2 position

    Lưu ý: chỉ tính trên tối đa 500 key có click cao nhất mỗi kỳ.
    % thay đổi là null khi kỳ trước = 0 (không chia cho 0).
    """
    check_site(site_url)
    curr = gsc_client.search_performance(
        site_url, days=days, dimension=dimension, limit=DERIVED_FETCH_LIMIT
    )
    prev = gsc_client.search_performance(
        site_url, days=days, dimension=dimension,
        limit=DERIVED_FETCH_LIMIT, offset_periods=1
    )
    result = gsc_derived.compare_periods(curr["rows"], prev["rows"], limit)
    return json.dumps({
        "site_url": site_url,
        "dimension": dimension,
        "current_period": {"from": curr["from"], "to": curr["to"]},
        "previous_period": {"from": prev["from"], "to": prev["to"]},
        **result,
    }, ensure_ascii=False, indent=2)


###check_site###
def encode_cursor(start_row: int) -> str:
    return base64.urlsafe_b64encode(str(start_row).encode()).decode()


def decode_cursor(cursor: str) -> int:
    try:
        return int(base64.urlsafe_b64decode(cursor.encode()).decode())
    except Exception:
        raise ValueError(
            "Cursor không hợp lệ. Bỏ tham số cursor để lấy từ trang đầu."
        ) from None


def trim_rows(data: dict) -> dict:
    """Bỏ bớt rows cuối nếu vượt ngưỡng. Luôn giữ ít nhất 1 row."""
    rows = data["rows"]
    original = len(rows)
    if original == 0:
        return {**data, "truncated": False}

    # thà vượt ngưỡng chút còn hơn trả rỗng
    while len(rows) > 1 and len(
        json.dumps({**data, "rows": rows}, ensure_ascii=False)
    ) > MAX_CONTENT_CHARS:
        rows = rows[:-1]

    if len(rows) == original:
        return {**data, "truncated": False}

    return {
        **data,
        "rows": rows,
        "truncated": True,
        "omitted_rows": original - len(rows),
        "hint": (
            f"Đã bỏ {original - len(rows)} dòng cuối để vừa context. "
            "Dùng next_cursor để lấy tiếp, hoặc giảm limit / hỏi hẹp hơn."
        ),
    }



def _run_http() -> None:
    """Chạy HTTP server + route /health trên cùng app Starlette."""
    factory = getattr(mcp, "streamable_http_app", None)

    if factory is None:
        sys.stderr.write(
            "[gsc] SDK không có streamable_http_app() → /health không khả dụng.\n"
            "      Chạy mcp.run(transport='streamable-http') thuần.\n"
        )
        mcp.run(transport="streamable-http")
        return

    from starlette.responses import JSONResponse
    import uvicorn

    app = factory()

    async def health(_request):
        payload = gsc_client.health()
        payload["transport"] = "http"
        payload["port"] = HTTP_PORT
        payload["tools"] = len(mcp._tool_manager._tools)
        return JSONResponse(payload)

    app.add_route("/health", health, methods=["GET"])
    sys.stderr.write(f"[gsc] /health  : http://{'127.0.0.1' if HTTP_HOST == '0.0.0.0' else HTTP_HOST}:{HTTP_PORT}/health\n")

    try:
        uvicorn.run(app, host=HTTP_HOST, port=HTTP_PORT, log_level="warning")
    except OSError as e:
        sys.stderr.write(
            f"\n[gsc] LỖI: không bind được {HTTP_HOST}:{HTTP_PORT} — {e}\n"
            f"      Kiểm tra: ss -tlnp | grep {HTTP_PORT}\n\n"
        )
        sys.exit(2)


if __name__ == "__main__":


    _banner()

    if TRANSPORT == "http":
        log.info("Khởi động HTTP server tại %s:%d%s", HTTP_HOST, HTTP_PORT, HTTP_PATH)
        _run_http()
    else:
        mcp.run(transport="stdio")