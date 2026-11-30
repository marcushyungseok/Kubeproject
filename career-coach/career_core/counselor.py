"""AI 진로 선생님 상담 로직 (UI·웹 프레임워크와 무관).

PPoy 등 다른 서비스에서는 이 모듈의 reply_stream / parse_markers 만 가져다 쓰면 된다.

profile 예:
    {"nickname": "하늘", "grade": "중2", "likes": ["과학", "그림"],
     "hobbies": "유튜브 편집", "worry": "하고 싶은 게 없어요", "school_level": "보통"}
history: [{"role": "user"|"assistant", "content": str}, ...]  (assistant 내용은 표시 포함 원문)
"""
import re
from datetime import date

from . import llm
from .prompts import MODES, system_prompt

MARKER_RE = re.compile(r"<<\s*(choices|stage|ready)\s*:?\s*([^>]*)>>")
MAX_TURNS = 40
MAX_CHARS = 1500


def school_period(d: date) -> str:
    m = d.month
    if m in (1, 2):
        return "겨울방학 (곧 새 학년 시작)"
    if 3 <= m <= 6:
        return "1학기"
    if m in (7, 8):
        return "여름방학 (곧 2학기)"
    if m in (9, 10, 11):
        return "2학기"
    return "2학기 말 (곧 겨울방학)"


def profile_text(profile: dict, today: date | None = None) -> str:
    today = today or date.today()
    def val(key, default="(입력 안 함)"):
        v = profile.get(key)
        if isinstance(v, list):
            v = ", ".join(str(x) for x in v if x)
        return str(v).strip()[:300] if v else default

    return (
        "[학생 프로필]\n"
        f"- 오늘 날짜: {today.isoformat()} / 지금 시기: {school_period(today)}\n"
        f"- 부르는 이름: {val('nickname', '학생')}\n"
        f"- 학년: {val('grade')}\n"
        f"- 좋아하는 과목: {val('likes')}\n"
        f"- 취미·관심사: {val('hobbies')}\n"
        f"- 성적 수준(본인 생각): {val('school_level')}\n"
        f"- 지금 고민: {val('worry')}\n"
    )


def clean_history(history: list[dict]) -> list[dict]:
    """클라이언트가 보낸 대화를 검증해 API 형식으로 바꾼다."""
    out = []
    for m in history[-MAX_TURNS:]:
        role = m.get("role")
        text = str(m.get("content", "")).strip()[:MAX_CHARS * 2]
        if role not in ("user", "assistant") or not text:
            continue
        if out and out[-1]["role"] == role:
            out[-1]["content"] += "\n" + text
        else:
            out.append({"role": role, "content": text})
    while out and out[0]["role"] != "user":
        out.pop(0)
    return out


def build_messages(profile: dict, history: list[dict]) -> list[dict]:
    opener = profile_text(profile) + "\n(상담을 시작해 주세요.)"
    msgs = [{"role": "user", "content": opener}]
    rest = clean_history(history)
    if rest:
        msgs.append({"role": "assistant", "content": "네, 프로필을 확인했어요."})
        msgs.extend(rest)
    return msgs


def parse_markers(text: str) -> dict:
    """답장 원문에서 표시를 떼어내 {text, choices, stage, ready} 로 돌려준다."""
    choices, stage, ready = [], None, False
    for kind, body in MARKER_RE.findall(text):
        if kind == "choices":
            choices = [c.strip() for c in body.split("|") if c.strip()][:4]
        elif kind == "stage":
            m = re.search(r"\d+", body)
            stage = int(m.group()) if m else None
        else:
            ready = True
    return {"text": MARKER_RE.sub("", text).strip(), "choices": choices, "stage": stage, "ready": ready}


async def reply_stream(profile: dict, history: list[dict], mode: str = "explore"):
    """다음 선생님 답장을 조각 단위로 흘려보낸다 (표시 포함 원문)."""
    if mode not in MODES:
        mode = "explore"
    if not llm.available():
        yield offline_reply(profile, history)
        return
    system = system_prompt(mode) + "\n" + pacing_hint(history)
    async for chunk in llm.stream_text(system, build_messages(profile, history)):
        yield chunk


def pacing_hint(history: list[dict]) -> str:
    """학생 답 수에 맞춰 지금 단계를 알려 준다. 모델이 너무 빨리/느리게 가는 것을 막는다."""
    n = sum(1 for m in history if m.get("role") == "user")
    stage = 1 if n == 0 else 2 if n <= 2 else 3 if n <= 4 else 4 if n <= 6 else 5
    hint = (f"[진행 안내] 지금까지 학생 답 {n}개. 이번 답장은 {stage}단계 질문으로 한다"
            " (학생이 이미 다음 단계 이야기를 하면 그 단계로 가도 되지만 한 단계씩만).")
    if stage == 4:
        hint += " 학생이 가설을 고르지 않아도 같은 질문을 되풀이하지 말고 다음으로 넘어간다."
    if n >= 8:
        hint += (" 이제 마무리할 때다. 리포트를 만들어 줄지 묻고"
                 " <<choices: 리포트 만들기 | 조금 더 이야기하기>> <<ready>> 를 붙인다.")
    return hint


# ---------------------------------------------------------------- 오프라인 데모
def offline_reply(profile: dict, history: list[dict]) -> str:
    """API 키 없이도 화면 흐름을 확인할 수 있는 대본 상담."""
    name = (profile.get("nickname") or "학생").strip()[:10]
    likes = profile.get("likes") or []
    like = likes[0] if likes else "좋아하는 과목"
    turn = sum(1 for m in history if m.get("role") == "user")
    script = [
        f"반가워요, {name}님. 저는 오늘 함께 진로를 고민해 볼 AI 진로 선생님이에요. "
        f"프로필에 {like}을(를) 좋아한다고 적어 주었네요. 요즘 가장 시간 가는 줄 모르고 하는 일은 뭐예요?"
        "<<choices: 게임이나 영상 | 그림·만들기 | 친구랑 이야기 | 잘 모르겠어요>><<stage: 1>>",
        "좋아요, 그 이야기를 들으니 무언가에 푹 빠지는 힘이 있는 것 같아요. "
        "사람, 물건, 자료, 아이디어 중 무엇을 다룰 때 가장 즐거워요?"
        "<<choices: 사람 | 물건·기계 | 자료·숫자 | 아이디어>><<stage: 2>>",
        "그렇군요. 혹시 수업이나 동아리에서 그런 걸 해 보고 뿌듯했던 순간이 있었나요? 짧게 들려줄래요?<<stage: 2>>",
        "멋진 경험이에요. 주변에서 '이건 네가 잘한다'는 말을 들은 적이 있나요? "
        "그리고 나중에 일할 때 무엇이 제일 중요할 것 같아요?"
        "<<choices: 안정적인 것 | 돈을 많이 버는 것 | 의미 있는 일 | 자유로운 일>><<stage: 3>>",
        "지금까지 이야기를 보면 탐구하고 만들어 내는 쪽에 힘이 있어 보여요. 그래서 세 가지를 가설로 떠올려 봤어요. "
        "데이터 분석가(관련 학과: 통계·컴퓨터), UX 디자이너(산업디자인·HCI), 과학 커뮤니케이터(과학교육·미디어). "
        "이 중 끌리는 것과 아닌 것을 말해 줄래요?<<choices: 데이터 분석가 | UX 디자이너 | 과학 커뮤니케이터 | 다 아니에요>><<stage: 4>>",
        "좋아요. 그럼 남은 학년 동안 해볼 것을 같이 정해 봐요. 이번 학기엔 관련 책 한 권과 짧은 프로젝트 하나, "
        "다음 학년엔 선택 과목과 동아리를 맞춰 보는 거예요. 지금까지 내용을 정리해서 진로 리포트를 만들어 줄까요?"
        "<<choices: 리포트 만들기 | 조금 더 이야기하기>><<stage: 5>>",
    ]
    if turn < len(script):
        return script[turn]
    return (f"{name}님, 오늘 정말 잘 이야기해 주었어요. 지금까지 내용을 바탕으로 리포트를 정리해 볼게요."
            "<<stage: 5>><<ready>>")
