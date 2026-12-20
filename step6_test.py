"""Bước 6: verify message lỗi có actionable, không stack trace."""

import asyncio
from pathlib import Path

import gsc_client


def main():
    cases = [
        ("property không tồn tại", "sc-domain:khong-ton-tai-abc.xyz"),
        ("property hợp lệ", "sc-domain:dlteam.io.vn"),
    ]
    for name, site in cases:
        print(f"\n--- {name} ---")
        try:
            data = gsc_client.search_performance(site, days=28, limit=5)
            print(f"ok, {len(data['rows'])} rows")
        except ValueError as e:
            print("ValueError:", e)


if __name__ == "__main__":
    main()