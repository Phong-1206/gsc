"""Bước 4: lớp MCP. Chỉ mô tả tool, không chứa logic gọi API."""

import json

from mcp.server.fastmcp import FastMCP

import gsc_client

mcp = FastMCP("gsc")


@mcp.tool()
def gsc_list_properties() -> str:
    """Liệt kê các property Google Search Console mà tài khoản đang đăng nhập có quyền truy cập.

    Dùng khi: cần biết có những property nào, hoặc cần lấy giá trị site_url
    chính xác trước khi gọi các tool khác.
    Trả về: JSON array, mỗi phần tử gồm site_url và permission.
    """
    return json.dumps(gsc_client.list_properties(), ensure_ascii=False, indent=2)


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

    Lưu ý: dữ liệu GSC trễ 2-3 ngày, nên khoảng ngày tự động lùi 3 ngày.

    Trả về: JSON gồm site_url, from, to, rows[] với key/clicks/impressions/ctr/position.
    """
    data = gsc_client.search_performance(site_url, days, dimension, limit)
    return json.dumps(data, ensure_ascii=False, indent=2)


if __name__ == "__main__":
    mcp.run()