"""Claude API 호출만 담당하는 얇은 계층.

ANTHROPIC_API_KEY(또는 `ant auth login` 자격 증명)가 없으면 available() 가 False 이고,
상위 모듈은 오프라인 데모 상담으로 대신 동작한다.
"""
import json
import os

import anthropic

MODEL = os.environ.get("CAREER_MODEL", "claude-opus-5-5")
CHAT_EFFORT = os.environ.get("CAREER_CHAT_EFFORT", "low")
REPORT_EFFORT = os.environ.get("CAREER_REPORT_EFFORT", "medium")
# 안전 분류기가 요청을 거절하면 서버가 다른 모델로 이어서 답하게 한다.
FALLBACK_BETA = "server-side-fallback-2026-07-01"

_client = None


def available() -> bool:
    if os.environ.get("CAREER_OFFLINE") == "1":
        return False
    return bool(os.environ.get("ANTHROPIC_API_KEY") or os.environ.get("ANTHROPIC_AUTH_TOKEN"))


def client() -> anthropic.AsyncAnthropic:
    global _client
    if _client is None:
        _client = anthropic.AsyncAnthropic()
    return _client


async def stream_text(system: str, messages: list[dict]):
    """상담 답장을 조각(str) 단위로 흘려보낸다."""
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


async def json_call(system: str, user: str, schema: dict) -> dict:
    """스키마에 맞는 JSON 을 받는다 (리포트 생성용)."""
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
