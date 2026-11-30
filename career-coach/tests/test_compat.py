"""OpenAI 호환(OpenRouter, PPoy 키) 경로를 가짜 서버로 확인."""
import asyncio
import json

import httpx

from career_core import llm
from career_core.prompts import REPORT_SCHEMA


def _fake(request: httpx.Request) -> httpx.Response:
    body = json.loads(request.content)
    assert request.headers["authorization"] == "Bearer test-key"
    if body.get("stream"):
        chunks = ["반가워요", ", 하늘님.<<stage: 1>>"]
        sse = "".join(f"data: {json.dumps({'choices': [{'delta': {'content': c}}]})}\n\n" for c in chunks)
        return httpx.Response(200, text=sse + "data: [DONE]\n\n")
    report = {k: [] for k in REPORT_SCHEMA["required"]}
    return httpx.Response(200, json={"choices": [{"message": {"content": "```json\n" + json.dumps(report) + "\n```"}}]})


def _setup(monkeypatch):
    for k in ("CAREER_OFFLINE", "ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN", "CAREER_LLM_API_KEY"):
        monkeypatch.delenv(k, raising=False)
    monkeypatch.setenv("PPOY_LLM_API_KEY", "test-key")
    monkeypatch.setenv("PPOY_LLM_MODELS", "some/model")
    real = httpx.AsyncClient
    monkeypatch.setattr(llm.httpx, "AsyncClient", lambda **kw: real(transport=httpx.MockTransport(_fake), **kw))


def test_compat_stream_and_json(monkeypatch):
    _setup(monkeypatch)
    assert llm.provider() == "compat"

    async def run():
        text = "".join([t async for t in llm.stream_text("sys", [{"role": "user", "content": "hi"}])])
        data = await llm.json_call("sys", "u", REPORT_SCHEMA)
        return text, data

    text, data = asyncio.run(run())
    assert text == "반가워요, 하늘님.<<stage: 1>>"
    assert set(REPORT_SCHEMA["required"]) <= set(data)


def test_fallback_endpoint(monkeypatch):
    for k in ("CAREER_OFFLINE", "ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN", "PPOY_LLM_API_KEY"):
        monkeypatch.delenv(k, raising=False)
    monkeypatch.setenv("CAREER_LLM_API_KEY", "bad")
    monkeypatch.setenv("CAREER_LLM_BASE_URL", "https://primary.example/v1")
    monkeypatch.setenv("CAREER_LLM_MODEL", "anthropic/claude-haiku")
    monkeypatch.setenv("CAREER_LLM_FALLBACK_API_KEY", "test-key")
    monkeypatch.setenv("CAREER_LLM_FALLBACK_BASE_URL", "https://fallback.example/v1")
    monkeypatch.setenv("CAREER_LLM_FALLBACK_MODEL", "gemini-x")

    def route(req):
        if req.url.host == "primary.example":
            return httpx.Response(402, json={"error": "no credit"})
        return _fake(req)

    real = httpx.AsyncClient
    monkeypatch.setattr(llm.httpx, "AsyncClient", lambda **kw: real(transport=httpx.MockTransport(route), **kw))

    async def run():
        text = "".join([t async for t in llm.stream_text("sys", [{"role": "user", "content": "hi"}])])
        data = await llm.json_call("sys", "u", REPORT_SCHEMA)
        return text, data

    text, data = asyncio.run(run())
    assert text.startswith("반가워요")
    assert set(REPORT_SCHEMA["required"]) <= set(data)
