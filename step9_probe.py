"""Bước 9a: xem RAW response + RAW error của Sitemaps API."""

import json

import gsc_client

SITE = "sc-domain:dlteam.io.vn"


def main():
    svc = gsc_client.get_service()

    print("=== sitemaps().list() ===")
    try:
        raw = svc.sitemaps().list(siteUrl=SITE).execute()
        print("keys top:", list(raw.keys()))
        print("RAW:", json.dumps(raw, ensure_ascii=False, indent=2)[:800])
    except Exception as e:
        print(f"LOẠI: {type(e).__name__}")
        print(f"STATUS: {getattr(getattr(e, 'resp', None), 'status', '?')}")
        print(f"STR(E): {str(e)[:600]}")

    print("\n=== sitemaps().get() với path không tồn tại ===")
    try:
        raw = svc.sitemaps().get(
            siteUrl=SITE, feedpath="https://dlteam.io.vn/sitemap-khong-ton-tai.xml"
        ).execute()
        print("RAW:", json.dumps(raw, ensure_ascii=False, indent=2)[:500])
    except Exception as e:
        print(f"LOẠI: {type(e).__name__}")
        print(f"STATUS: {getattr(getattr(e, 'resp', None), 'status', '?')}")
        print(f"STR(E): {str(e)[:600]}")

    print("\n=== sites().get() để xem permission ===")
    try:
        raw = svc.sites().get(siteUrl=SITE).execute()
        print("RAW:", json.dumps(raw, ensure_ascii=False, indent=2))
    except Exception as e:
        print(f"LOẠI: {type(e).__name__}")
        print(f"STR(E): {str(e)[:400]}")


if __name__ == "__main__":
    main()