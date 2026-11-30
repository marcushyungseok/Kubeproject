"""LLM 호출만 담당하는 얇은 계층. 두 가지 연결 방식을 지원한다.

1) Anthropic Claude API — ANTHROPIC_API_KEY(또는 ANTHROPIC_AUTH_TOKEN)가 있으면 사용.
2) OpenAI 호환 API(OpenRouter 등) — PPoy 와 같은 키를 쓰기 위한 방식.
   CAREER_LLM_API_KEY / CAREER_LLM_BASE_URL / CAREER_LLM_MODEL,
   없으면 PPoy 변수 PPOY_LLM_API_KEY / PPOY_LLM_BASE_URL / PPOY_LLM_MODELS 를 읽는다.
   기본 연결이 실패하면 CAREER_LLM_FALLBACK_API_KEY / _BASE_URL / _MODEL 로 넘어간다
   (예: 기본 OpenRouter Haiku, 예비 Gemini 직접 호출).

둘 다 없으면 available() 가 False 이고, 상위 모듈은 오프라인 데모 상담으로 동작한다.
"""
import json
import logging
import os
import re

import anthropic
import httpx

MODEL = os.environ.get("CAREER_MODEL", "claude-opus-5-5")
CHAT_EFFORT = os.environ.get("CAREER_CHAT_EFFORT", "low")
REPORT_EFFORT = os.environ.get("CAREER_REPORT_EFFORT", "medium")
# 안전 분류기가 요청을 거절하면 서버가 다른 모델로 이어서 답하게 한다.
FALLBACK_BETA = "server-side-fallback-2026-07-01"
TIMEOUT = float(os.environ.get("CAREER_LLM_TIMEOUT", "120"))

_client = None
log = logging.getLogger("uvicorn.error")


def _endpoint(prefix: str, ppoy: bool = False):
    env = os.environ.get
    key = env(f"{prefix}_API_KEY") or (env("PPOY_LLM_API_KEY", "") if ppoy else "")
    if not key:
        return None
    base = (env(f"{prefix}_BASE_URL") or (env("PPOY_LLM_BASE_URL") if ppoy else None)
            or "https://openrouter.ai/api/v1").rstrip("/")
    models = env(f"{prefix}_MODEL") or (env("PPOY_LLM_MODELS", "") if ppoy else "")
    models = [m.strip() for m in models.split(",") if m.strip()] or ["anthropic/claude-haiku-4.5"]
    return key, base, models


def _endpoints():
    """(키, 주소, 모델들) 목록. 앞의 것이 실패하면 다음 것으로 넘어간다.
    기본: CAREER_LLM_* (예: OpenRouter Haiku), 예비: CAREER_LLM_FALLBACK_* (예: Gemini 직접)."""
    return [e for e in (_endpoint("CAREER_LLM", ppoy=True), _endpoint("CAREER_LLM_FALLBACK")) if e]


def _compat():  # 하위 호환
    eps = _endpoints()
    return eps[0] if eps else ("", "", [])


def _attempts():
    for key, base, models in _endpoints():
        for model in models:
            yield key, base, model


def _no_reasoning(base: str) -> dict:
    """상담 답장은 짧아서 숨은 추론을 끈다 (OpenRouter 에서만 지원되는 파라미터)."""
    return {"reasoning": {"enabled": False}} if "openrouter.ai" in base else {}


def _log_usage(kind: str, model: str, usage: dict | None):
    if usage:
        log.info("career-coach %s answered by %s (in=%s out=%s)", kind, model,
                 usage.get("prompt_tokens"), usage.get("completion_tokens"))
    else:
        log.info("career-coach %s answered by %s", kind, model)


def provider() -> str:
    if os.environ.get("CAREER_OFFLINE") == "1":
        return "offline"
    if os.environ.get("ANTHROPIC_API_KEY") or os.environ.get("ANTHROPIC_AUTH_TOKEN"):
        return "anthropic"
    if _compat()[0]:
        return "compat"
    return "offline"


def available() -> bool:
    return provider() != "offline"


def client() -> anthropic.AsyncAnthropic:
    global _client
    if _client is None:
        _client = anthropic.AsyncAnthropic()
    return _client


# ------------------------------------------------------------------ 상담 스트리밍
async def stream_text(system: str, messages: list[dict]):
    """상담 답장을 조각(str) 단위로 흘려보낸다."""
    if provider() == "compat":
        async for t in _compat_stream(system, messages):
            yield t
        return
    async with client().beta.messages.stream(
        model=MODEL,
        max_tokens=4000,
        system=[{"type": "text", "text": system, "cache_control": {"type": "ephemeral"}}],
        messages=messages,
        output_config={"effort": CHAT_EFFORT},
        betas=[FALLBACK_BETA],
        fallbacks="default",
    ) as stream:
        async for text in stream.text_stream:
            yield text
        final = await stream.get_final_message()
    if final.stop_reason == "refusal":
        yield "\n\n이 이야기는 제가 도와드리기 어려워요. 다른 고민으로 이어가 볼까요?"


async def _compat_stream(system: str, messages: list[dict]):
    body = {"messages": [{"role": "system", "content": system}, *messages],
            "temperature": 0.6, "stream": True, "stream_options": {"include_usage": True}}
    last = None
    async with httpx.AsyncClient(timeout=TIMEOUT) as http:
        for key, base, model in _attempts():
            sent, usage = False, None
            try:
                async with http.stream("POST", f"{base}/chat/completions",
                                       headers={"Authorization": f"Bearer {key}", "X-Title": "Career Coach"},
                                       json={**body, "model": model, **_no_reasoning(base)}) as r:
                    r.raise_for_status()
                    async for line in r.aiter_lines():
                        if not line.startswith("data:"):
                            continue
                        data = line[5:].strip()
                        if data == "[DONE]":
                            break
                        try:
                            obj = json.loads(data)
                        except ValueError:
                            continue
                        usage = obj.get("usage") or usage
                        choices = obj.get("choices") or [{}]
                        delta = (choices[0].get("delta") or {}).get("content")
                        if delta:
                            sent = True
                            yield delta
                if sent:
                    _log_usage("chat", model, usage)
                    return
            except Exception as e:  # 다음 모델/연결로
                last = e
                log.warning("career-coach chat model %s failed: %s", model, type(e).__name__)
                if sent:
                    raise
    raise last or RuntimeError("빈 응답")


# ------------------------------------------------------------------ 리포트(JSON)
async def json_call(system: str, user: str, schema: dict) -> dict:
    """스키마에 맞는 JSON 을 받는다 (리포트 생성용)."""
    if provider() == "compat":
        return await _compat_json(system, user, schema)
    async with client().beta.messages.stream(
        model=MODEL,
        max_tokens=16000,
        system=system,
        messages=[{"role": "user", "content": user}],
        output_config={"effort": REPORT_EFFORT, "format": {"type": "json_schema", "schema": schema}},
        betas=[FALLBACK_BETA],
        fallbacks="default",
    ) as stream:
        final = await stream.get_final_message()
    if final.stop_reason == "refusal":
        raise RuntimeError("리포트 생성이 거절되었습니다.")
    text = next(b.text for b in final.content if b.type == "text")
    return json.loads(text)


async def _compat_json(system: str, user: str, schema: dict) -> dict:
    sys = (system + "\n\n반드시 아래 JSON 스키마에 맞는 JSON 객체 하나만 출력한다. 다른 글은 쓰지 않는다.\n"
           + json.dumps(schema, ensure_ascii=False))
    last = None
    async with httpx.AsyncClient(timeout=TIMEOUT) as http:
        for key, base, model in _attempts():
            try:
                r = await http.post(f"{base}/chat/completions",
                                    headers={"Authorization": f"Bearer {key}", "X-Title": "Career Coach"},
                                    json={"model": model, "temperature": 0.3,
                                          "messages": [{"role": "system", "content": sys},
                                                       {"role": "user", "content": user}]})
                r.raise_for_status()
                data = extract_json(r.json()["choices"][0]["message"]["content"] or "")
                missing = [k for k in schema.get("required", []) if k not in data]
                if missing:
                    raise ValueError(f"missing keys: {missing}")
                _log_usage("report", model, r.json().get("usage"))
                return data
            except Exception as e:
                last = e
                log.warning("career-coach report model %s failed: %s", model, type(e).__name__)
    raise last or RuntimeError("no model")


def extract_json(text: str) -> dict:
    m = re.search(r"```(?:json)?\s*(.*?)```", text, re.S)
    if m:
        text = m.group(1)
    start, end = text.find("{"), text.rfind("}")
    return json.loads(text[start:end + 1])
