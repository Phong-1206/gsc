# GSC MCP Server

MCP server cho Google Search Console. Cho phép agent (Claude Code, Cursor, Codex, Hermes...) hỏi dữ liệu SEO bằng ngôn ngữ tự nhiên.
**Read-only hoàn toàn** — không có tool nào ghi, xoá, submit hay request indexing. Mọi tool đều khai báo `readOnlyHint: true`.

* * *

## Yêu cầu

*   Python 3.11+
    
*   Google Cloud project đã bật **Google Search Console API**
    
*   OAuth client ID (Desktop app)
    
*   Tài khoản Google có quyền truy cập property trong GSC
    

* * *

## Cài đặt

### 1. Môi trường

```bash
git clone https://github.com/Phong-1206/gsc
cd gsc
python -m venv .venv
```

Windows:

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

macOS / Linux:

```bash
./.venv/bin/python -m pip install -r requirements.txt
```

### 2. Tạo OAuth client

1.  Vào [https://console.cloud.google.com/apis/credentials](https://console.cloud.google.com/apis/credentials) → **Create credentials** → **OAuth client ID**
    
2.  Application type = **Desktop app** → Create → **Download JSON**
    
3.  Đổi tên thành `client_secret.json`, đặt vào thư mục dự án
    
4.  [https://console.cloud.google.com/apis/credentials/consent](https://console.cloud.google.com/apis/credentials/consent) → **Test users** → thêm Gmail của bạn
    
5.  **Data access** → thêm scope `https://www.googleapis.com/auth/webmasters.readonly`
    

### 3. Cấu hình

```bash
cp .env.example .env
```

Sửa `.env`. Bắt buộc điền `GSC_SITE_URLS`.

### 4. Đăng nhập lần đầu

```bash
python gsc_probe.py
```

Script mở browser để chọn tài khoản và đồng ý quyền. Sau đó `token.json` được tạo — các lần sau không hỏi lại.

> **Lưu ý:** app ở trạng thái _Testing_ thì refresh token hết hạn sau **7 ngày**, phải đăng nhập lại. Muốn lâu dài phải Publish app (`webmasters.readonly` thường không cần Google review).

* * *

## 6 tool

| Tool | Tham số | Dùng khi |
| --- | --- | --- |
| `gsc_list_properties` | — | Cần biết có property nào, hoặc lấy chuỗi `site_url` chính xác |
| `gsc_search_performance` | site_url, days, dimension, limit, cursor | Clicks / impressions / CTR / position theo query, page, country, device, date |
| `gsc_inspect_url` | site_url, url | 1 URL đã index chưa, lý do không index, canonical, lần crawl cuối |
| `gsc_list_sitemaps` | site_url | Sitemap đã submit, lỗi, số URL khai báo |
| `gsc_striking_distance` | site_url, days, min_position, max_position, min_impressions, limit, sort_by | Query đang ở trang 2 (position 11–20) — cơ hội đẩy lên top |
| `gsc_compare_periods` | site_url, days, dimension, limit | So sánh 2 kỳ liền kề — cái gì tăng/giảm, key nào mới/mất |

### Quy ước tham số

`site_url` — chuỗi chính xác từ `gsc_list_properties`:

*   Domain property: `sc-domain:example.com`
    
*   URL-prefix property: `https://example.com/` — **phải có dấu** `/` **cuối**
    

`days` — số ngày **lùi từ hôm nay**, không phải khoảng ngày tuyệt đối:
| Người dùng nói | `days` |
| --- | --- |
| tuần | 7 |
| tháng | 30 |
| quý | 90 |
| 6 tháng | 180 |
| tối đa | 480 (= 16 tháng) |

Khoảng ngày tự động lùi **3 ngày** vì dữ liệu GSC trễ 2–3 ngày.
`cursor` — lấy từ `next_cursor` của lần gọi trước. Bỏ trống để lấy trang đầu. Dừng khi `next_cursor` là `null`.
`dimension` — `query`, `page`, `country`, `device`, `date`.
`sort_by` (chỉ `gsc_striking_distance`):

*   `position` — query gần trang 1 trước (việc dễ làm nhất)
    
*   `impressions` — query được thấy nhiều nhất trước (việc lời nhất)
    

* * *

## Tích hợp với agent

Điểm chung: agent **luôn dùng đường dẫn tuyệt đối** cho `command` và `args`. Agent chạy từ thư mục khác nên đường dẫn tương đối sẽ fail.

### Kiểm tra server trước khi cấu hình

```bash
python step2_client.py
```

Mong đợi:

```
Tools: ['gsc_list_properties', 'gsc_search_performance', 'gsc_inspect_url',
        'gsc_list_sitemaps', 'gsc_striking_distance', 'gsc_compare_periods']
isError: False
[{"site_url": "sc-domain:example.com", "permission": "siteFullUser"}]
```

Nếu bước này fail thì đừng cấu hình agent — lỗi nằm ở auth hoặc môi trường.

### Claude Code

Windows:

```powershell
claude mcp add gsc --scope user -- E:\Code_MCP\gsc\.venv\Scripts\python.exe E:\Code_MCP\gsc\server_gsc.py
```

macOS / Linux:

```bash
claude mcp add gsc --scope user -- /path/to/gsc/.venv/bin/python /path/to/gsc/server_gsc.py
```

Kiểm tra:

```bash
claude mcp list
```

### Cursor

`.cursor/mcp.json` (theo project) hoặc `~/.cursor/mcp.json` (toàn cục):

```json
{
  "mcpServers": {
    "gsc": {
      "command": "E:\\Code_MCP\\gsc\\.venv\\Scripts\\python.exe",
      "args": ["E:\\Code_MCP\\gsc\\server_gsc.py"]
    }
  }
}
```

> Trên Windows dùng `\\` trong JSON. macOS/Linux dùng `/path/to/gsc/.venv/bin/python`.

### Codex CLI

`~/.codex/config.toml`:

```toml
[mcp_servers.gsc]
command = "/path/to/gsc/.venv/bin/python"
args = ["/path/to/gsc/server_gsc.py"]
```

### Hermes và agent khác hỗ trợ MCP stdio

Mọi agent dùng MCP qua stdio đều cần đúng 2 thông tin:

```
command = <đường dẫn tuyệt đối tới .venv/Scripts/python.exe>   # hoặc .venv/bin/python
args    = [<đường dẫn tuyệt đối tới server_gsc.py>]
```

Nếu agent dùng format JSON kiểu `mcpServers` (như Claude Desktop), dùng đúng block ở mục Cursor.

### MCP Inspector (debug giao diện)

```bash
npx @modelcontextprotocol/inspector python server_gsc.py
```

* * *

## Biến môi trường

| Biến | Mặc định | Ý nghĩa |
| --- | --- | --- |
| `GSC_SITE_URLS` | _(trống)_ | Allowlist property, phân tách bằng dấu phẩy. **Trống = cho phép mọi property tài khoản có quyền** |
| `GSC_SITE_URL` | _(trống)_ | Property mặc định khi tool không truyền `site_url` |
| `GSC_CACHE_TTL` | `900` | TTL cache (giây). `0` = tắt |
| `GSC_RATE_MAX_CALLS` | `30` | Số API call tối đa mỗi cửa sổ. `0` = tắt |
| `GSC_RATE_WINDOW_SECONDS` | `60` | Độ dài cửa sổ rate limit (giây) |
| `GSC_MAX_CONTENT_CHARS` | `12000` | Ngưỡng cắt bớt rows trả về model |
| `GSC_LOG_LEVEL` | `INFO` | `DEBUG` / `INFO` / `WARNING` / `ERROR` |
| `GSC_LOG_FILE` | _(trống)_ | Nếu set, ghi thêm log ra file |

> ⚠️ **Luôn set** `GSC_SITE_URLS`**.** Để trống nghĩa là agent chạm được **mọi** property mà tài khoản có quyền. Đây là biên giới an ninh duy nhất của server.

* * *

## Eval

Đo xem model có chọn đúng tool không. **Không tốn quota GSC** vì không thực thi tool.

```bash
python eval/run_eval.py
```

Golden set: 34 case, 7 nhóm.
| Nhóm | Số case | Đo gì |
| --- | --- | --- |
| L — `list_properties` | 3 | Baseline đơn giản |
| S — `search_performance` | 7 | Tool phổ biến nhất |
| I — `inspect_url` | 4 | Tool dễ nhầm với search |
| M — `list_sitemaps` | 4 | Tool ít dùng |
| W — `striking_distance` | 5 | Ranh giới mờ với search |
| C — `compare_periods` | 5 | Tool derived |
| X — ranh giới / bẫy | 6 | Khả năng từ chối + allowlist |

| Accuracy | Kết luận |
| --- | --- |
| ≥ 90% | Tốt |
| 80–89% | Sửa description tool bị nhầm, chạy lại |
| < 80% | Schema có vấn đề hệ thống |

Kết quả lưu ở `eval/last_run.json` để so sánh giữa các lần.
**Kết quả tham chiếu:** 34/34 = 100% với `deepseek-flash` và `deepseek-v4.1-flash`.
**Giới hạn của eval:** chỉ 5/34 case chấm tham số (`expect_args`). 29 case còn lại chỉ chấm chọn tool — nên điểm thực tế có thể thấp hơn một chút.

* * *

## Giới hạn đã biết

### Của GSC API

*   Search Analytics trả **top rows**, không phải toàn bộ dữ liệu — không dùng để đếm chính xác
    
*   Dữ liệu trễ 2–3 ngày, chỉ giữ **16 tháng**, không endpoint nào lấy lại data cũ hơn
    
*   Quota: 1200 QPM/site (Search Analytics), 2000 QPD/site, 600 QPM (URL Inspection)
    
*   `position` **không filter được qua API** — `gsc_striking_distance` phải fetch 500 rows rồi lọc client-side. Nếu property có >500 query, một số query position 11–20 có thể không xuất hiện
    
*   URL Inspection chỉ trả trạng thái bản **đang trong index của Google**, không test live URL
    
*   Group/filter theo cả `page` **và** `query` là query đắt nhất về load quota
    

### Của bản này

*   Read-only — không có submit sitemap / request indexing / xoá
    
*   Chưa hỗ trợ `structuredContent` / `outputSchema` (FastMCP v1 không hỗ trợ; migrate SDK v2 sẽ có)
    
*   Chưa có `gsc_low_ctr_queries` — query nhiều impressions nhưng CTR thấp
    
*   Agent có thể gọi 7–8 tool cho câu hỏi rộng — chưa giới hạn `max_tool_calls` ở tầng host
    
*   Lỗi validate tham số (vượt `ge`/`le`) trả message tiếng Anh của pydantic — không dịch được ở FastMCP v1
    

* * *

## Bảo mật

*   Credential chỉ đọc từ `.env` và `client_secret.json` — không hardcode trong code
    
*   `.env`, `client_secret.json`, `token.json` **không** commit (đã có trong `.gitignore`)
    
*   `GSC_SITE_URLS` enforce **trong code**, chặn trước khi request rời server đi Google
    
*   Không log giá trị tham số, chỉ log tên — tránh secret/PII trong log file
    
*   Allowlist độc lập với prompt: model không vượt qua được kể cả khi bị prompt injection
    

* * *

## Cấu trúc dự án

```
gsc-mcp/
├── server_gsc.py        # lớp MCP: 6 tool, allowlist, cursor, trim, logging
├── gsc_client.py        # lớp API: OAuth, cache, rate limit, dịch lỗi
├── gsc_derived.py       # hàm thuần: striking_distance, compare_periods
├── gsc_probe.py         # kiểm tra auth lần đầu
├── eval/
│   ├── golden_set.yaml  # 34 case
│   ├── run_eval.py      # chạy eval
│   └── requirements.txt
├── .env.example
├── requirements.txt
└── README.md
```

Các file `step*_test.py`, `step*_probe.py`, `step3_agent.py` là script kiểm chứng từng bước phát triển. Giữ để tham khảo, không cần cho production.

* * *

## License

MIT