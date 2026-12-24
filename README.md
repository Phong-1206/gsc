# GSC MCP Server

MCP server cho **Google Search Console** — cho phép AI agent (Claude Code, Cursor, Codex, Hermes...) truy vấn dữ liệu SEO bằng ngôn ngữ tự nhiên.

*   **Read-only hoàn toàn**: không có tool ghi, xoá, submit hay request indexing. Mọi tool đều khai báo `readOnlyHint: true`.
    
*   **Hỗ trợ 2 transport song song**: `stdio` (mặc định) và `streamable-http` (`:3690/mcp`).
    
*   **Sẵn sàng cho Docker**: tách riêng CLI lấy token (`gsc_auth.py`), mount secret read-only (`:ro`), tự reload token qua `mtime`.
    
*   **Mã nguồn mở (MIT)**: miễn phí sử dụng, fork, chỉnh sửa và nâng cấp cho cộng đồng.
    

* * *

## Trạng thái dự án

**Phiên bản hiện tại:** v1 — **End-to-End PASS** (đã test thật với Docker, HTTP client và agent Hermes).
| Hạng mục | Trạng thái |
| --- | --- |
| 6 tool read-only (Search Console API v1 / webmasters v3) | Hoàn thành |
| Allowlist property (`GSC_SITE_URLS`) enforce trong code | Hoàn thành |
| Schema cứng (`enum`, `min/max`, `Field description`) + lỗi tự sửa | Hoàn thành |
| Phân trang bằng `cursor` + cắt gọn `trim_rows` có cảnh báo | Hoàn thành |
| Logging/audit ra `stderr`, cache TTL, rate limiter (chỉ tính cache miss) | Hoàn thành |
| Golden set eval 34 case (`deepseek-flash` & `deepseek-v4.1-flash`) | 34/34 (100%) |
| Đóng gói Docker + mount `/data:ro` + fail-fast khi thiếu `refresh_token` | Hoàn thành |
| Auth CLI headed-headless (`gsc_auth.py`) + tự reload token qua `mtime` | Hoàn thành |
| Streamable HTTP (`:3690/mcp`) + health check (`GET /health`) | Hoàn thành |
| Auth cho HTTP public (Basic Auth / Cloudflare Access / Bearer) | Chưa làm — cần trước khi public |
| Test concurrency nhiều request song song (đo blocking event loop) | Chưa làm |
| Tool `gsc_low_ctr_queries` (filter query CTR thấp, impressions cao) | Kế hoạch |
| Mở rộng `expect_args` trong eval (hiện 5/34 case) | Kế hoạch |
| Auto-scan port trên host (3690 → 3691...) | Kế hoạch |
| Migrate lên MCP Python SDK v2 (`MCPServer`, `structuredContent`) | Kế hoạch |

> **Lưu ý về version SDK:** dự án hiện ghim `mcp>=1.10,<2` (protocol era `2025-11-25`). SDK v2 đổi `FastMCP` → `MCPServer` và chuyển field sang `snake_case`.

* * *

## 6 tool

| Tool | Tham số | Dùng khi |
| --- | --- | --- |
| `gsc_list_properties` | — | Cần biết tài khoản có property nào và lấy chuỗi `site_url` chính xác |
| `gsc_search_performance` | `site_url`, `days`, `dimension`, `limit`, `cursor` | Xem clicks / impressions / CTR / position theo `query`, `page`, `country`, `device`, `date` |
| `gsc_inspect_url` | `site_url`, `url` | Kiểm tra 1 URL đã index chưa, lý do chưa index, canonical, lần crawl cuối |
| `gsc_list_sitemaps` | `site_url` | Liệt kê sitemap đã submit, lỗi/cảnh báo, số URL khai báo |
| `gsc_striking_distance` | `site_url`, `days`, `min_position`, `max_position`, `min_impressions`, `limit`, `sort_by` | Tìm từ khoá trang 2 (`position` 11–20) có cơ hội đẩy lên top |
| `gsc_compare_periods` | `site_url`, `days`, `dimension`, `limit` | So sánh 2 kỳ liền kề: tổng delta, từ khoá tăng/giảm, mới/mất |

### Quy ước tham số

*   `site_url`: chuỗi chính xác từ `gsc_list_properties`
    *   Domain property: `sc-domain:example.com`
        
    *   URL-prefix property: `https://example.com/` (**phải có dấu** `/` **cuối**)
        
*   `days`: số ngày **lùi từ hôm nay** (múi giờ Pacific `America/Los_Angeles`, tự động lùi **3 ngày** vì dữ liệu GSC trễ 2–3 ngày)
    

| Người dùng nói | `days` |
| --- | --- |
| tuần | `7` |
| tháng | `30` |
| quý | `90` |
| 6 tháng | `180` |
| tối đa | `480` (16 tháng) |

*   `cursor`: lấy từ `next_cursor` của lần gọi trước; bỏ trống để lấy trang đầu; dừng khi `next_cursor` là `null`.
    
*   `sort_by` (chỉ `gsc_striking_distance`):
    *   `position` (mặc định): query gần trang 1 nhất lên đầu (dễ làm nhất)
        
    *   `impressions`: query có nhiều lượt hiển thị nhất lên đầu (tiềm năng lớn nhất)
        

* * *

## Kiến trúc & cách hoạt động

Dự án tách 3 tiến trình độc lập, chỉ chia sẻ file `data/token.json`:

```text
gsc_auth.py   (chạy tay trên host, mở browser + paste URL)  ──ghi──▶  data/token.json
server stdio  (agent spawn theo phiên)                      ──đọc──▶  data/token.json
server http   (chạy thường trực :3690/mcp, cache chung)     ──đọc──▶  data/token.json
```

*   **Vì sao HTTP tốt hơn stdio khi dùng nhiều agent/phiên?** Stdio spawn 1 process riêng mỗi phiên → cache và rate limiter tách rời. HTTP dùng chung 1 process → cache dùng chung xuyên request và kiểm soát đúng tổng quota Google.
    
*   **Tự reload token qua** `mtime`: khi bạn chạy `gsc_auth.py` ghi `token.json` mới, server HTTP đang chạy tự nhận và rebuild client ở request kế tiếp (không cần restart).
    
*   **Chịu được mount read-only (**`:ro`**)**: `refresh_token` không đổi khi gia hạn `access_token`, nên server không bắt buộc ghi lại file khi refresh.
    

* * *

## Cài đặt & sử dụng

### Yêu cầu

*   Python 3.11+ (hoặc Docker)
    
*   Google Cloud project đã bật **Google Search Console API**
    
*   OAuth 2.0 Client ID loại **Desktop app**
    
*   Tài khoản Google có quyền truy cập property trong GSC
    

### Bước 1: Tạo OAuth client trên Google Cloud

1.  Vào [https://console.cloud.google.com/apis/library/searchconsole.googleapis.com](https://console.cloud.google.com/apis/library/searchconsole.googleapis.com) → **Enable** API.
    
2.  Vào [https://console.cloud.google.com/apis/credentials](https://console.cloud.google.com/apis/credentials) → **Create credentials** → **OAuth client ID** → Application type: **Desktop app**.
    
3.  Tải JSON về, đổi tên thành `client_secret.json`, đặt vào thư mục `data/`.
    
4.  Vào [https://console.cloud.google.com/apis/credentials/consent](https://console.cloud.google.com/apis/credentials/consent):
    *   **Test users**: thêm Gmail của bạn
        
    *   **Data access**: thêm scope `https://www.googleapis.com/auth/webmasters.readonly`
        

### Bước 2: Lấy `token.json` bằng `gsc_auth.py` (chạy trên host)

OAuth flow không chạy được trong container (không có browser). Chạy `gsc_auth.py` trên máy có Python:

```bash
git clone https://github.com/Phong-1206/gsc
cd gsc-mcp
python -m venv .venv

# Windows
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe gsc_auth.py

# macOS / Linux
./.venv/bin/python -m pip install -r requirements.txt
./.venv/bin/python gsc_auth.py
```

Luồng đăng nhập (headed-headless — mở browser ở bất kỳ thiết bị nào, kể cả điện thoại):

1.  Script in URL đăng nhập Google ra terminal.
    
2.  Mở URL trên browser → đăng nhập và đồng ý quyền.
    
3.  Browser redirect về `http://localhost:8765/?code=...` (trang báo "không kết nối được" là bình thường).
    
4.  Copy **toàn bộ URL** trên thanh địa chỉ và dán lại vào terminal.
    
5.  Script kiểm tra `state`, đổi `code` lấy token và lưu vào `data/token.json`.
    

> **Lưu ý:** app ở trạng thái _Testing_ thì `refresh_token` hết hạn sau **7 ngày** (cần chạy lại `gsc_auth.py`). Muốn dùng lâu dài hãy **Publish** app (`webmasters.readonly` thường không cần Google review) và đặt `GSC_REFRESH_TOKEN_LIFETIME_DAYS=0`.

### Bước 3A: Chạy bằng Docker (khuyến nghị cho HTTP)

Dùng image có sẵn trên Docker Hub:

```bash
docker run -d --name gsc-mcp \
  --restart unless-stopped \
  -p 127.0.0.1:3690:3690 \
  -v "$(pwd)/data:/data:ro" \
  -e GSC_TRANSPORT=http \
  -e GSC_HTTP_HOST=0.0.0.0 \
  -e GSC_HTTP_PORT=3690 \
  -e GSC_HTTP_PATH=/mcp \
  -e GSC_SITE_URLS=sc-domain:example.com \
  ttp1206/gsc-mcp:latest
```

Hoặc dùng `docker-compose.yml`:

```yaml
services:
  gsc-mcp:
    image: ttp1206/gsc-mcp:latest # hoặc: build: .
    container_name: gsc-mcp
    restart: unless-stopped
    environment:
      GSC_TRANSPORT: http
      GSC_HTTP_HOST: "0.0.0.0"
      GSC_HTTP_PORT: "3690"
      GSC_HTTP_PATH: /mcp
      GSC_SITE_URLS: sc-domain:example.com
      GSC_CACHE_TTL: "900"
      GSC_RATE_MAX_CALLS: "30"
      GSC_RATE_WINDOW_SECONDS: "60"
      GSC_REFRESH_TOKEN_LIFETIME_DAYS: "7"
      GSC_LOG_LEVEL: INFO
      GSC_DATA_DIR: /data
    ports:
      # CHỈ publish trên loopback của host
      - "127.0.0.1:3690:3690"
    volumes:
      - ./data:/data:ro
    healthcheck:
      test: ["CMD", "python", "-c", "import urllib.request; urllib.request.urlopen('http://127.0.0.1:3690/health', timeout=3)"]
      interval: 30s
      timeout: 5s
      retries: 3
      start_period: 10s
```

Kiểm tra sau khi chạy:

```bash
docker compose ps
docker compose logs --tail=30     # phải thấy: [gsc] tools : 6
curl -s http://127.0.0.1:3690/health | python3 -m json.tool
```

### Bước 3B: Chạy trực tiếp bằng Python (stdio hoặc HTTP)

```bash
cp .env.example .env
# sửa GSC_SITE_URLS trong .env

# Chế độ stdio (mặc định)
python server_gsc.py

# Chế độ HTTP
GSC_TRANSPORT=http GSC_HTTP_HOST=127.0.0.1 GSC_HTTP_PORT=3690 python server_gsc.py
```

* * *

## Health Check (`GET /health`)

Endpoint dành cho người và monitoring (route Starlette, **không phải** MCP tool, không gọi Google API).
Ví dụ response:

```json
{
  "status": "ok",
  "sites": ["sc-domain:example.com"],
  "token": {
    "exists": true,
    "hours_since_auth": 0.9,
    "has_refresh_token": true,
    "access_expires_in_seconds": 3180,
    "refresh_expires_in_hours_estimate": 167.1,
    "refresh_expiry_is_estimate": true
  },
  "cache": { "enabled": true, "entries": 4, "ttl_seconds": 900 },
  "rate": { "enabled": true, "used_in_window": 2, "limit": 30, "window_seconds": 60 },
  "warnings": [],
  "transport": "http",
  "port": 3690,
  "tools": 6
}
```

*   `status: "warning"` (HTTP vẫn 200) khi `GSC_SITE_URLS` trống, thiếu `token.json`, thiếu `refresh_token` hoặc token sắp hết hạn ước lượng.
    
*   Google không công bố hạn `refresh_token`, nên `refresh_expires_in_hours_estimate` là ước lượng `mtime + GSC_REFRESH_TOKEN_LIFETIME_DAYS`.
    

* * *

## Tích hợp với agent

### Qua HTTP Streamable (khi server Docker đang chạy)

*   Endpoint MCP: `http://127.0.0.1:3690/mcp`
    
*   Health check: `http://127.0.0.1:3690/health`
    

Đã kiểm chứng end-to-end với **Hermes** và MCP Python client (`streamablehttp_client`).

### Qua stdio (luôn dùng đường dẫn tuyệt đối)

**Claude Code:**

```bash
# macOS / Linux
claude mcp add gsc --scope user -- /path/to/gsc/.venv/bin/python /path/to/gsc/server_gsc.py

# Windows PowerShell
claude mcp add gsc --scope user -- E:\Code_MCP\gsc\.venv\Scripts\python.exe E:\Code_MCP\gsc\server_gsc.py
```

**Cursor** (`.cursor/mcp.json` hoặc `~/.cursor/mcp.json`):

```json
{
  "mcpServers": {
    "gsc": {
      "command": "/path/to/gsc/.venv/bin/python",
      "args": ["/path/to/gsc/server_gsc.py"],
      "env": {
        "GSC_SITE_URLS": "sc-domain:example.com"
      }
    }
  }
}
```

> Trên Windows dùng `\\` trong JSON.

**Codex CLI** (`~/.codex/config.toml`):

```toml
[mcp_servers.gsc]
command = "/path/to/gsc/.venv/bin/python"
args = ["/path/to/gsc/server_gsc.py"]

[mcp_servers.gsc.env]
GSC_SITE_URLS = "sc-domain:example.com"
```

**MCP Inspector (debug giao diện):**

```bash
npx @modelcontextprotocol/inspector python server_gsc.py
```

* * *

## Biến môi trường

| Biến | Mặc định | Ý nghĩa |
| --- | --- | --- |
| `GSC_SITE_URLS` | _(trống)_ | Allowlist property, phân tách dấu phẩy. **Trống = cho phép mọi property tài khoản có quyền** |
| `GSC_SITE_URL` | _(trống)_ | Property mặc định khi không truyền `site_url` |
| `GSC_DATA_DIR` | thư mục code (Docker: `/data`) | Nơi chứa `client_secret.json` và `token.json` |
| `GSC_TRANSPORT` | `stdio` | `stdio` hoặc `http` |
| `GSC_HTTP_HOST` | `0.0.0.0` | Host bind bên trong container/process |
| `GSC_HTTP_PORT` | `3690` | Cổng HTTP |
| `GSC_HTTP_PATH` | `/mcp` | Đường dẫn endpoint Streamable HTTP |
| `GSC_CACHE_TTL` | `900` | TTL cache (giây). `0` = tắt |
| `GSC_RATE_MAX_CALLS` | `30` | Số API call tối đa mỗi cửa sổ (chỉ tính cache miss). `0` = tắt |
| `GSC_RATE_WINDOW_SECONDS` | `60` | Độ dài cửa sổ rate limit (giây) |
| `GSC_MAX_CONTENT_CHARS` | `12000` | Ngưỡng cắt bớt rows trả về model |
| `GSC_REFRESH_TOKEN_LIFETIME_DAYS` | `7` | Số ngày ước lượng `refresh_token` (app Testing). `0` = tắt cảnh báo |
| `GSC_LOG_LEVEL` | `INFO` | `DEBUG` / `INFO` / `WARNING` / `ERROR` (luôn ghi `stderr`) |
| `GSC_LOG_FILE` | _(trống)_ | Nếu set, ghi thêm log ra file |

* * *

## Bảo mật (đọc kỹ trước khi deploy)

*   **Luôn đặt** `GSC_SITE_URLS`: allowlist được enforce **trong code** (trước khi gọi Google), độc lập với prompt.
    
*   **HTTP server chưa có authentication ở tầng app**: `GSC_SITE_URLS` chỉ chặn _property nào_, không chặn _ai đang gọi_.
    *   Dùng nội bộ: chỉ publish `-p 127.0.0.1:3690:3690` trên host.
        
    *   Nếu mở ra internet qua domain/reverse proxy: **bắt buộc** đặt lớp auth phía trước (Cloudflare Access + Service Token, Nginx/Caddy Basic Auth có `proxy_buffering off`, hoặc Bearer middleware).
        
*   **Không bake secret vào image**: `client_secret.json`, `token.json`, `.env` đều nằm trong `.gitignore` và `.dockerignore`; mount qua `/data:ro`.
    
*   **Không log giá trị tham số**: `@audit` chỉ log tên tham số, thời gian chạy, kích thước và lỗi.
    

* * *

## Eval (đo độ chính xác chọn tool)

```bash
python eval/run_eval.py
```

*   Golden set **34 case**, 7 nhóm (`L/S/I/M/W/C/X`).
    
*   **0 quota GSC**: chỉ lấy `tool_calls`, không thực thi tool.
    
*   Phân loại lỗi: `wrong_tool`, `wrong_args`, `should_not_call`.
    
*   Tham chiếu: đạt **34/34 (100%)** với cả `deepseek-flash` và `deepseek-v4.1-flash`.
    
*   Giới hạn: hiện chỉ **5/34** case chấm tham số (`expect_args`).
    

* * *

## Giới hạn đã biết

**Của Google Search Console API:**

*   Search Analytics trả **top rows**, không phải toàn bộ dữ liệu.
    
*   Dữ liệu trễ 2–3 ngày, chỉ giữ **16 tháng**.
    
*   Quota: 1.200 QPM/site (Search Analytics), 2.000 QPD & 600 QPM/site (URL Inspection).
    
*   `position` không filter được qua API → `gsc_striking_distance` fetch tối đa 500 rows rồi lọc phía server.
    
*   URL Inspection chỉ kiểm tra bản **đang trong index** của Google, không test live URL.
    

**Của phiên bản hiện tại:**

*   Read-only (chưa có write tools).
    
*   Chưa có `structuredContent` / `outputSchema` (giới hạn FastMCP v1).
    
*   Chưa có authentication tích hợp cho HTTP public.
    
*   Chưa giới hạn `max_tool_calls` (câu hỏi rộng có thể khiến model gọi 7–8 tool).
    
*   Lỗi validation `ge`/`le`/`Literal` trả message tiếng Anh từ Pydantic (không dịch được ở FastMCP v1).
    

* * *

## Cấu trúc thư mục

```text
gsc-mcp/
├── server_gsc.py        # lớp MCP: 6 tool, allowlist, cursor, trim, HTTP + /health, @audit
├── gsc_client.py        # lớp API: OAuth token reload (mtime), cache, rate limit, dịch lỗi
├── gsc_derived.py       # hàm thuần: striking_distance, compare_periods
├── gsc_auth.py          # CLI lấy refresh_token (headed-headless, paste URL callback)
├── gsc_probe.py         # script kiểm tra auth & API lần đầu
├── eval/
│   ├── golden_set.yaml  # 34 case đánh giá chọn tool & tham số
│   ├── run_eval.py      # chạy eval (0 quota GSC)
│   └── requirements.txt
├── data/                # KHÔNG commit — mount vào /data:ro
│   ├── client_secret.json
│   └── token.json
├── Dockerfile
├── docker-compose.yml
├── .dockerignore
├── .env.example
├── requirements.txt
└── README.md
```

* * *

## Đóng góp & giấy phép

Dự án phát hành theo giấy phép **MIT** — miễn phí cho cộng đồng sử dụng, fork, chỉnh sửa và mở rộng. Mọi Pull Request và Issue đều được hoan nghênh.