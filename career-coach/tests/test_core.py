import asyncio
import os

os.environ["CAREER_OFFLINE"] = "1"

from fastapi.testclient import TestClient  # noqa: E402

from career_core import make_report, parse_markers, reply_stream  # noqa: E402
from career_core.counselor import build_messages, clean_history  # noqa: E402
from career_core.prompts import REPORT_SCHEMA  # noqa: E402
from server import app  # noqa: E402

PROFILE = {"nickname": "하늘", "grade": "중2", "likes": ["과학"], "worry": "하고 싶은 게 없어요"}


def test_parse_markers():
    p = parse_markers("좋아요.<<choices: 사람 | 물건 >><<stage: 2>>")
    assert p == {"text": "좋아요.", "choices": ["사람", "물건"], "stage": 2, "ready": False}
    assert parse_markers("끝!<<ready>>")["ready"] is True


def test_clean_history_merges_and_starts_with_user():
    h = clean_history([{"role": "assistant", "content": "a"}, {"role": "user", "content": "b"},
                       {"role": "user", "content": "c"}, {"role": "system", "content": "x"}])
    assert h == [{"role": "user", "content": "b\nc"}]


def test_build_messages_alternates():
    msgs = build_messages(PROFILE, [{"role": "assistant", "content": "안녕"}, {"role": "user", "content": "네"}])
    roles = [m["role"] for m in msgs]
    assert roles[0] == "user" and all(a != b for a, b in zip(roles, roles[1:]))


def test_offline_flow_reaches_ready():
    history = []
    for _ in range(8):
        text = "".join(asyncio.run(_collect(reply_stream(PROFILE, history))))
        history += [{"role": "assistant", "content": text}, {"role": "user", "content": "네"}]
    assert any(parse_markers(m["content"])["ready"] for m in history if m["role"] == "assistant")


async def _collect(gen):
    return [c async for c in gen]


def test_offline_report_matches_schema_keys():
    r = asyncio.run(make_report(PROFILE, []))
    for k in REPORT_SCHEMA["required"]:
        assert k in r
    for k in REPORT_SCHEMA["properties"]["parent_summary"]["required"]:
        assert k in r["parent_summary"]


def test_api_endpoints():
    c = TestClient(app)
    s = c.get("/api/status").json()
    assert s["online"] is False and len(s["stages"]) == 5
    r = c.post("/api/chat", json={"profile": PROFILE, "history": []})
    assert r.status_code == 200 and "하늘" in r.text
    assert c.post("/api/chat", json={"profile": PROFILE, "mode": "jeongsi"}).status_code == 400
    assert c.post("/api/report", json={"profile": PROFILE, "history": []}).json()["careers"]
    assert c.get("/").status_code == 200


def test_pacing_hint():
    from career_core.counselor import pacing_hint
    h = lambda n: [{"role": "user", "content": "x"}] * n  # noqa: E731
    assert "1단계" in pacing_hint(h(0)) and "4단계" in pacing_hint(h(5))
    assert "<<ready>>" in pacing_hint(h(8)) and "<<ready>>" not in pacing_hint(h(6))
