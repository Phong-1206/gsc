"""Bước 14d: verify GET /health. Mỗi case dùng port riêng để tránh TIME_WAIT."""

import json
import os
import socket
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path

BASE = Path(__file__).resolve().parent
PY = sys.executable
HOST = "127.0.0.1"
BASE_PORT = 3700


def port_open(host: str, port: int) -> bool:
    with socket.socket() as s:
        s.settimeout(0.3)
        return s.connect_ex((host, port)) == 0


def wait_port(port: int, timeout: float = 15.0) -> bool:
    end = time.time() + timeout
    while time.time() < end:
        if port_open(HOST, port):
            return True
        time.sleep(0.3)
    return False


def wait_port_closed(port: int, timeout: float = 10.0) -> bool:
    end = time.time() + timeout
    while time.time() < end:
        if not port_open(HOST, port):
            return True
        time.sleep(0.3)
    return False


def fetch(port: int) -> tuple[int, dict]:
    with urllib.request.urlopen(f"http://{HOST}:{port}/health", timeout=5) as r:
        return r.status, json.loads(r.read().decode("utf-8"))


def run_case(label: str, port: int, extra_env: dict, check) -> None:
    print(f"\n########## {label} (port {port}) ##########")

    if port_open(HOST, port):
        print(f"FAIL: port {port} đang bị chiếm từ trước")
        sys.exit(1)

    env = {
        **os.environ,
        "GSC_TRANSPORT": "http",
        "GSC_HTTP_HOST": "0.0.0.0",
        "GSC_HTTP_PORT": str(port),
        **extra_env,
    }
    proc = subprocess.Popen(
        [PY, str(BASE / "server_gsc.py")],
        env=env, cwd=str(BASE),
        stdout=subprocess.PIPE, stderr=subprocess.PIPE,
    )

    try:
        if not wait_port(port):
            print("FAIL: port không mở")
            _, err = proc.communicate(timeout=3)
            print(err.decode("utf-8", "replace")[-1500:])
            sys.exit(1)

        code, payload = fetch(port)
        print(f"HTTP {code}")
        print(json.dumps(payload, ensure_ascii=False, indent=2))
        check(code, payload, port)
        print("-> OK")
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=8)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait(timeout=3)
        if not wait_port_closed(port):
            print(f"! Cảnh báo: port {port} vẫn chưa đóng sau khi kill")


def case_a(code, p, port):
    assert code == 200, code
    assert p["tools"] == 6, f"tools={p['tools']}"
    assert p["transport"] == "http"
    assert p["port"] == port, f"port trong payload={p['port']} != {port}"
    assert p["token"]["exists"] is True
    assert p["token"]["has_refresh_token"] is True
    assert "refresh_expires_in_hours_estimate" in p["token"]
    assert p["token"]["refresh_expiry_is_estimate"] is True
    assert "access_expires_in_seconds" in p["token"]
    assert p["rate"]["limit"] == 30
    assert p["status"] == "ok", p["warnings"]


def case_b(code, p, port):
    assert code == 200, code
    assert p["status"] == "warning", p["status"]
    assert any("GSC_SITE_URLS trống" in w for w in p["warnings"]), p["warnings"]
    assert p["sites"] == []


def case_c_factory(empty_dir: str):
    def check(code, p, port):
        assert code == 200, code
        assert p["token"]["exists"] is False
        assert any("KHÔNG tồn tại" in w for w in p["warnings"]), p["warnings"]
    return check


def main():
    run_case("A. đầy đủ", BASE_PORT + 0, {}, case_a)
    run_case("B. GSC_SITE_URLS trống", BASE_PORT + 1, {"GSC_SITE_URLS": ""}, case_b)

    empty = tempfile.mkdtemp(prefix="gsc-empty-")
    run_case("C. token.json không tồn tại", BASE_PORT + 2,
             {"GSC_DATA_DIR": empty}, case_c_factory(empty))

    print("\n=== TẤT CẢ PASS ===")


if __name__ == "__main__":
    main()