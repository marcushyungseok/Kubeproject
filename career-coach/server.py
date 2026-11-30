"""AI 진로 선생님 웹 서버. 실행: uvicorn server:app --port 8090"""
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.responses import StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from career_core import MODES, STAGE_NAMES, make_report, reply_stream
from career_core import llm

app = FastAPI(title="AI 진로 선생님")


class Turn(BaseModel):
    role: str
    content: str = Field(max_length=6000)


class ChatIn(BaseModel):
    profile: dict = {}
    history: list[Turn] = Field(default_factory=list, max_length=80)
    mode: str = "explore"


@app.get("/api/status")
def status():
    return {
        "online": llm.available(),
        "stages": STAGE_NAMES,
        "modes": [{"id": k, "label": v["label"], "enabled": v["enabled"]} for k, v in MODES.items()],
    }


@app.post("/api/chat")
async def chat(body: ChatIn):
    if body.mode in MODES and not MODES[body.mode]["enabled"]:
        raise HTTPException(400, "아직 준비 중인 상담 모드예요.")
    history = [t.model_dump() for t in body.history]

    async def gen():
        try:
            async for chunk in reply_stream(body.profile, history, body.mode):
                yield chunk
        except Exception:
            yield "\n\n잠시 연결이 불안정해요. 조금 뒤에 다시 보내 주세요."

    return StreamingResponse(gen(), media_type="text/plain; charset=utf-8",
                             headers={"Cache-Control": "no-store", "X-Accel-Buffering": "no"})


@app.post("/api/report")
async def report(body: ChatIn):
    history = [t.model_dump() for t in body.history]
    if sum(1 for t in history if t["role"] == "user") < 2 and llm.available():
        raise HTTPException(400, "리포트를 만들기엔 이야기가 아직 짧아요.")
    try:
        return await make_report(body.profile, history)
    except Exception:
        raise HTTPException(502, "리포트를 만들지 못했어요. 잠시 뒤 다시 시도해 주세요.")


app.mount("/", StaticFiles(directory=Path(__file__).parent / "web", html=True), name="web")
