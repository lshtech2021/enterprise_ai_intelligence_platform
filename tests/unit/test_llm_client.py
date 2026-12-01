"""LLM client: provider payload, thinking switch, and error diagnostics."""

import json
from typing import Any

import httpx
import pytest
from eaip_agent.llm import chat_completion


async def test_chat_completion_sends_thinking_switch() -> None:
    requests: list[dict[str, Any]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        requests.append(json.loads(request.content))
        return httpx.Response(
            200,
            json={"choices": [{"message": {"content": '{"title": "ok"}'}}]},
        )

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        content = await chat_completion(
            [{"role": "user", "content": "hello"}],
            base_url="https://api.deepseek.com",
            api_key="sk-test",
            model="deepseek-flash",
            thinking="disabled",
            fake=False,
            client=client,
        )

    assert content == '{"title": "ok"}'
    assert requests[0]["model"] == "deepseek-flash"
    assert requests[0]["thinking"] == {"type": "disabled"}


async def test_chat_completion_omits_thinking_by_default() -> None:
    requests: list[dict[str, Any]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        requests.append(json.loads(request.content))
        return httpx.Response(200, json={"choices": [{"message": {"content": "ok"}}]})

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        await chat_completion(
            [{"role": "user", "content": "hello"}],
            base_url="https://api.openai.com",
            api_key="sk-test",
            model="gpt-4o-mini",
            fake=False,
            client=client,
        )

    assert "thinking" not in requests[0]


async def test_chat_completion_reports_provider_error_body() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            400,
            json={
                "error": {
                    "message": "Thinking mode does not support this tool_choice",
                    "type": "invalid_request_error",
                }
            },
        )

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        with pytest.raises(RuntimeError) as excinfo:
            await chat_completion(
                [{"role": "user", "content": "hello"}],
                base_url="https://api.deepseek.com",
                api_key="sk-test",
                model="deepseek-flash",
                fake=False,
                client=client,
            )

    message = str(excinfo.value)
    assert "HTTP 400" in message
    assert "Thinking mode does not support this tool_choice" in message
