#!/usr/bin/env bash
# AI 진로 선생님 로컬 실행. ANTHROPIC_API_KEY 가 없으면 데모(대본) 모드로 뜬다.
cd "$(dirname "$0")"
exec uvicorn server:app --host 0.0.0.0 --port "${PORT:-8090}" "$@"
