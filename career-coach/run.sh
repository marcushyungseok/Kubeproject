#!/usr/bin/env bash
# AI 진로 선생님 로컬 실행. ANTHROPIC_API_KEY 가 없으면 데모(대본) 모드로 뜬다.
# 같은 폴더에 .env 가 있으면 읽는다 (예: ANTHROPIC_API_KEY=...).
cd "$(dirname "$0")"
if [ -f .env ]; then set -a; . ./.env; set +a; fi
exec uvicorn server:app --host 0.0.0.0 --port "${PORT:-8090}" "$@"
