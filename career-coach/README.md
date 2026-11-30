# PPoy 진로 나침반 · AI 진로 선생님

학생이 AI 진로 선생님과 5단계로 대화하면, 흥미·강점·가치를 정리해
추천 진로 가설, 학기별 로드맵, 부모님께 드리는 요약까지 리포트로 만들어 주는 사이트.

## 실행

```bash
pip install -r requirements.txt
export ANTHROPIC_API_KEY=...   # 없으면 '데모 모드'(대본 상담 + 예시 리포트)로 뜸
./run.sh                       # http://localhost:8090
```

PPoy 와 같은 OpenRouter(OpenAI 호환) 키로도 돌릴 수 있다. `.env` 에
`PPOY_LLM_API_KEY`(또는 `CAREER_LLM_API_KEY`), `PPOY_LLM_BASE_URL`, `PPOY_LLM_MODELS`(또는 `CAREER_LLM_MODEL`) 를 두면
Anthropic 키가 없을 때 이 경로를 쓴다.
Google Gemini 키도 같은 방식으로 쓸 수 있다(맥미니 실행 설정):
`CAREER_LLM_API_KEY=<구글 키>`, `CAREER_LLM_BASE_URL=https://generativelanguage.googleapis.com/v1beta/openai`,
`CAREER_LLM_MODEL=gemini-3.8-flash,gemini-flash-latest`.
기본 연결이 실패할 때 넘어갈 예비 연결은 `CAREER_LLM_FALLBACK_API_KEY`, `CAREER_LLM_FALLBACK_BASE_URL`,
`CAREER_LLM_FALLBACK_MODEL` 로 둔다(예: 기본 OpenRouter Haiku, 예비 Gemini). 서버 로그에 답한 모델과 토큰 수가 남는다.

환경 변수: `CAREER_MODEL`(기본 claude-opus-5-5), `CAREER_CHAT_EFFORT`(기본 low),
`CAREER_REPORT_EFFORT`(기본 medium), `CAREER_OFFLINE=1`(강제 데모 모드), `PORT`.

## 구조

```
career_core/          ← 상담 로직. UI·웹 프레임워크와 무관 (PPoy 로 그대로 옮길 부분)
  prompts.py          상담 모드(MODES), 단계, 리포트 JSON 스키마
  counselor.py        reply_stream(profile, history, mode), parse_markers(text)
  report.py           make_report(profile, history) → 학생용 + parent_summary
  llm.py              Claude API 호출(스트리밍, 구조화 출력, 거절 시 서버측 fallback)
server.py             FastAPI: /api/status, /api/chat(스트리밍 텍스트), /api/report
web/                  모바일 우선 정적 화면 (처음 → 프로필 → 상담 → 리포트)
tests/                오프라인 모드 테스트 (pytest)
```

- 선생님 답장 끝의 `<<choices: A | B>>`, `<<stage: N>>`, `<<ready>>` 표시는 화면에서 버튼·단계 표시로 바뀐다.
- 상담 기록은 서버에 저장하지 않고 브라우저 localStorage 에만 둔다. 개인정보(실명·학교·연락처)는 묻지 않는다.

## 다음 단계

- **정시 원서 설계 모드**: `prompts.MODES["jeongsi"]` 가 자리만 잡혀 있다(`enabled: False`).
  대학별 입결 데이터를 연결한 뒤 프롬프트와 판정 도구를 붙이고 켜면 된다.
- **PPoy 컨설팅 서비스로 이식**: `career_core/` 를 `PPoy/app/` 아래로 복사하고,
  PPoy FastAPI 라우터에서 `reply_stream`, `make_report` 를 호출하면 된다.
  profile 은 PPoy 의 자녀 정보(children)에서 학년·관심사를 채워 넣고,
  `parent_summary` 는 학부모 화면에 바로 쓸 수 있다.
