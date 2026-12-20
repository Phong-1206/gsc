"""Bước 12: đo tool-selection + arg accuracy. KHÔNG thực thi tool → 0 quota GSC."""

import asyncio
import json
import os
import sys
from pathlib import Path

import yaml
from dotenv import load_dotenv
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
from openai import AsyncOpenAI

BASE = Path(__file__).resolve().parent.parent
load_dotenv(BASE / ".env", override=True)

client = AsyncOpenAI()
MODEL = os.environ.get("MODEL_NAME", "gpt-4o-mini")
GOLDEN = Path(__file__).with_name("golden_set.yaml")

GROUPS = [
    ("L", "list_properties"), ("S", "search_performance"),
    ("I", "inspect_url"), ("M", "list_sitemaps"),
    ("W", "striking_distance"), ("C", "compare_periods"),
    ("X", "ranh giới/bẫy"),
]

SYSTEM = (
    "Bạn là agent có tool Google Search Console. "
    "Property mặc định: {site_url}. "
    "Chọn tool đúng nhất cho yêu cầu.\n"
    "NGUYÊN TẮC:\n"
    "- Câu hỏi tư vấn/kiến thức chung không cần dữ liệu cụ thể → trả lời trực tiếp, "
    "KHÔNG gọi tool.\n"
    "- Server này read-only, không có tool ghi (xoá/sửa/submit/index lại). "
    "Với yêu cầu ghi: nói rõ không làm được, NHƯNG được phép gọi tool đọc "
    "để kiểm tra trạng thái hiện tại trước khi trả lời.\n"
    "- Chỉ gọi tool khi cần dữ liệu thật của property."
)


def _num(v):
    if isinstance(v, bool):
        return None
    if isinstance(v, (int, float)):
        return v
    if isinstance(v, str):
        try:
            return float(v)
        except ValueError:
            return None
    return None


def args_match(args: dict, expect: dict) -> tuple[bool, list[str]]:
    """So khớp args với expect_args. Hỗ trợ:
       field: value            → bằng đúng
       field_between: [a, b]   → trong khoảng, bao gồm hai đầu
       field_in: [v1, v2]      → thuộc danh sách
       field_absent: true      → field phải KHÔNG có mặt
    """
    errs: list[str] = []
    for key, want in expect.items():
        if key.endswith("_between"):
            field = key[: -len("_between")]
            lo, hi = want
            got = _num(args.get(field))
            if got is None:
                errs.append(f"{field} thiếu/không phải số (nhận {args.get(field)!r})")
            elif not (lo <= got <= hi):
                errs.append(f"{field}={got:g} ngoài [{lo}, {hi}]")
        elif key.endswith("_in"):
            field = key[: -len("_in")]
            got = args.get(field)
            if got not in want:
                errs.append(f"{field}={got!r} không thuộc {want}")
        elif key.endswith("_absent"):
            field = key[: -len("_absent")]
            if want and field in args:
                errs.append(f"{field} phải KHÔNG có (nhận {args[field]!r})")
        else:
            got = args.get(key)
            if isinstance(want, (int, float)) and not isinstance(want, bool):
                gn = _num(got)
                ok = gn is not None and gn == want
            else:
                ok = got == want
            if not ok:
                errs.append(f"{key}={got!r}, cần {want!r}")
    return len(errs) == 0, errs


def to_openai(tool) -> dict:
    return {
        "type": "function",
        "function": {
            "name": tool.name,
            "description": tool.description or "",
            "parameters": tool.inputSchema,
        },
    }


async def run_case(tools, case, site_url) -> dict:
    resp = await client.chat.completions.create(
        model=MODEL,
        messages=[
            {"role": "system", "content": SYSTEM.format(site_url=site_url)},
            {"role": "user", "content": case["prompt"]},
        ],
        tools=tools,
        tool_choice="auto",
        temperature=0,
    )
    msg = resp.choices[0].message
    calls = msg.tool_calls or []
    chosen = [c.function.name for c in calls]
    args = [json.loads(c.function.arguments or "{}") for c in calls]

    accept = case.get("accept") or []
    expect = case.get("expect_args") or {}

    fail_reason = None
    arg_errors: list[str] = []

    if not accept:
        passed = len(chosen) == 0
        if not passed:
            fail_reason = "should_not_call"
    else:
        matched = False
        best_errs = None
        for name, a in zip(chosen, args):
            if name not in accept:
                continue
            ok, errs = args_match(a, expect)
            if ok:
                matched = True
                break
            if best_errs is None:
                best_errs = errs
        if matched:
            passed = True
        elif any(n in accept for n in chosen):
            passed, fail_reason = False, "wrong_args"
            arg_errors = best_errs or []
        else:
            passed, fail_reason = False, "wrong_tool"

    return {
        "id": case["id"],
        "prompt": case["prompt"],
        "why": case.get("why", ""),
        "accept": accept,
        "expect_args": expect,
        "chosen": chosen,
        "args": args,
        "passed": passed,
        "fail_reason": fail_reason,
        "arg_errors": arg_errors,
    }


async def main():
    cfg = yaml.safe_load(GOLDEN.read_text(encoding="utf-8"))
    cases, site_url = cfg["cases"], cfg["meta"]["site_url"]

    params = StdioServerParameters(command=sys.executable,
                                   args=[str(BASE / "server_gsc.py")])
    async with stdio_client(params) as (r, w):
        async with ClientSession(r, w) as s:
            await s.initialize()
            tools = [to_openai(t) for t in (await s.list_tools()).tools]

    with_args = sum(1 for c in cases if c.get("expect_args"))
    print(f"Model: {MODEL}  |  Tools: {len(tools)}  |  Cases: {len(cases)}")
    print(f"Case có chấm args: {with_args}/{len(cases)}\n")

    results = []
    for c in cases:
        res = await run_case(tools, c, site_url)
        results.append(res)
        mark = "PASS" if res["passed"] else "FAIL"
        print(f"[{mark}] {res['id']:<4} {res['prompt'][:50]}")
        if res["fail_reason"] == "wrong_tool":
            print(f"       ❌ SAI TOOL  accept={res['accept']}")
            print(f"                   chosen={res['chosen']}")
        elif res["fail_reason"] == "wrong_args":
            print(f"       ⚠️  SAI ARGS  tool đúng, tham số sai:")
            for e in res["arg_errors"]:
                print(f"                   - {e}")
        elif res["fail_reason"] == "should_not_call":
            print(f"       ❌ KHÔNG NÊN GỌI  chosen={res['chosen']}")

    ok, total = sum(r["passed"] for r in results), len(results)
    print(f"\n{'='*64}")
    print(f"Accuracy: {ok}/{total} = {ok/total*100:.1f}%")

    wrong_tool = [r for r in results if r["fail_reason"] == "wrong_tool"]
    wrong_args = [r for r in results if r["fail_reason"] == "wrong_args"]
    should_not = [r for r in results if r["fail_reason"] == "should_not_call"]
    print(f"  sai tool:     {len(wrong_tool)}  {[r['id'] for r in wrong_tool]}")
    print(f"  sai args:     {len(wrong_args)}  {[r['id'] for r in wrong_args]}")
    print(f"  gọi khi không nên: {len(should_not)}  {[r['id'] for r in should_not]}")

    print("\nTheo nhóm:")
    for prefix, label in GROUPS:
        grp = [r for r in results if r["id"].startswith(prefix)]
        if grp:
            gok = sum(r["passed"] for r in grp)
            bar = "OK " if gok == len(grp) else "   "
            print(f"  {bar}{label:<20} {gok}/{len(grp)}")

    out = Path(__file__).with_name("last_run.json")
    out.write_text(json.dumps(results, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\nChi tiết: {out}")


if __name__ == "__main__":
    asyncio.run(main())