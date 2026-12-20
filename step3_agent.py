"""Bước 3: nối MCP server với model."""

import asyncio
import json
import os
import sys
from pathlib import Path

from dotenv import load_dotenv
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
from openai import AsyncOpenAI

BASE_DIR = Path(__file__).resolve().parent
load_dotenv(BASE_DIR / ".env", override=True)

client = AsyncOpenAI()
MODEL = os.environ.get("MODEL_NAME", "gpt-4o-mini")


def to_openai(tool) -> dict:
    return {
        "type": "function",
        "function": {
            "name": tool.name,
            "description": tool.description or "",
            "parameters": tool.inputSchema,
        },
    }


async def main(question: str):
    params = StdioServerParameters(
        command=sys.executable,
        args=[str(BASE_DIR / "server_gsc.py")],
    )

    async with stdio_client(params) as (read, write):
        async with ClientSession(read, write) as session:
            await session.initialize()

            tools = [to_openai(t) for t in (await session.list_tools()).tools]
            print(f"Đã nạp {len(tools)} tool.")

            messages = [{"role": "user", "content": question}]

            for _ in range(5):
                resp = await client.chat.completions.create(
                    model=MODEL, messages=messages, tools=tools
                )
                msg = resp.choices[0].message

                if not msg.tool_calls:
                    print("\nAI:", msg.content)
                    return

                messages.append(msg.model_dump(exclude_none=True))

                for call in msg.tool_calls:
                    args = json.loads(call.function.arguments or "{}")
                    print(f"  [model gọi] {call.function.name} {args}")

                    result = await session.call_tool(call.function.name, args)
                    text = "\n".join(c.text for c in result.content if c.type == "text")

                    messages.append({
                        "role": "tool",
                        "tool_call_id": call.id,
                        "content": text,
                    })

            print("\nHết 5 lượt mà chưa có câu trả lời.")


if __name__ == "__main__":
    asyncio.run(main(
        "Top 10 từ khoá mang nhiều click nhất của sc-domain:dlteam.io.vn "
        "trong 28 ngày gần đây là gì?"
    ))