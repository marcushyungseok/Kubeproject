"""상담 대화 → 진로 리포트(학생용 + 학부모용 요약) 생성."""
from . import llm
from .counselor import clean_history, parse_markers, profile_text
from .prompts import REPORT_SCHEMA, REPORT_SYSTEM


def transcript(history: list[dict]) -> str:
    lines = []
    for m in clean_history(history):
        who = "학생" if m["role"] == "user" else "선생님"
        text = parse_markers(m["content"])["text"] if m["role"] == "assistant" else m["content"]
        lines.append(f"{who}: {text}")
    return "\n".join(lines)


async def make_report(profile: dict, history: list[dict]) -> dict:
    if not llm.available():
        return offline_report(profile)
    user = (profile_text(profile) + "\n[상담 대화]\n" + transcript(history)
            + "\n\n위 내용으로 진로 리포트를 작성해 주세요.")
    return await llm.json_call(REPORT_SYSTEM, user, REPORT_SCHEMA)


def offline_report(profile: dict) -> dict:
    name = (profile.get("nickname") or "학생").strip()[:10]
    grade = profile.get("grade") or "현재 학년"
    return {
        "headline": f"궁금한 걸 끝까지 파고들어 결과물로 만드는 {name}",
        "summary": f"{name}님은 좋아하는 일에 깊이 몰입하고, 자료를 모아 무언가를 만들어 낼 때 즐거움을 느껴요. "
                   "아직 진로를 하나로 정하지 않았지만, 탐구와 표현이 함께 있는 분야에 관심이 커요. "
                   "지금은 여러 가설을 작게 실험해 보는 단계예요. (오프라인 데모 리포트)",
        "holland": {"code": "IA", "explanation": "탐구형(I)과 예술형(A)이 함께 보여요. 원리를 알아내고 그걸 자기 방식으로 표현하는 걸 좋아해요."},
        "strengths": ["한 가지에 오래 몰입하는 힘", "자료를 정리해 보기 좋게 만드는 감각", "새로운 도구를 빨리 익히는 능력"],
        "values": ["의미 있는 일", "자율성", "성장"],
        "careers": [
            {"title": "데이터 분석가", "why": "자료와 숫자를 다룰 때 즐겁다고 했어요.",
             "majors": ["통계학과", "컴퓨터공학과", "산업공학과"], "subjects": ["확률과 통계", "정보", "인공지능 기초"]},
            {"title": "UX 디자이너", "why": "만들기와 사람의 반응을 함께 좋아해요.",
             "majors": ["산업디자인학과", "HCI 융합전공", "심리학과"], "subjects": ["미술 창작", "정보", "심리학"]},
            {"title": "과학 커뮤니케이터", "why": "과학을 좋아하고 영상으로 설명하는 걸 즐겨요.",
             "majors": ["과학교육과", "미디어커뮤니케이션학과"], "subjects": ["물리학", "생명과학", "매체 의사소통"]},
        ],
        "roadmap": [
            {"period": f"{grade} 남은 학기", "actions": ["관심 분야 책 1권 읽고 한 줄 정리", "학교 동아리 중 탐구·제작 동아리 알아보기"]},
            {"period": "다음 학년 1학기", "actions": ["작은 프로젝트 하나 완성(영상, 앱, 조사 보고서 등)", "진로 체험 1회 참여"]},
            {"period": "다음 학년 2학기", "actions": ["선택 과목을 관심 학과에 맞춰 고르기", "프로젝트 결과를 포트폴리오로 모으기"]},
        ],
        "this_week": ["오늘 이야기한 직업 3개를 각각 5분씩 검색해 보기", "가장 끌리는 직업의 하루 일과 영상 1편 보기"],
        "parent_summary": {
            "overview": f"{name}는 관심 있는 일에 깊이 몰입하고, 탐구한 내용을 직접 만들어 보이는 데서 보람을 느낍니다. "
                        "현재 데이터·디자인·과학 소통 분야를 후보로 두고 탐색 중입니다. 아직 결정 단계가 아니라 경험을 넓히는 시기입니다.",
            "how_to_support": ["결과보다 과정을 물어봐 주세요", "관련 체험 프로그램이나 전시를 함께 찾아봐 주세요", "몰입하는 시간을 존중해 주세요"],
            "conversation_starters": ["요즘 만든 것 중에 제일 마음에 드는 게 뭐야?", "그 일을 하는 사람의 하루는 어떨 것 같아?"],
            "watch_out": "한 가지 진로로 빨리 정하라는 압박은 오히려 탐색을 멈추게 할 수 있어요.",
        },
        "offline": True,
    }
