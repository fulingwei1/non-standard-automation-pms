#!/bin/sh
# 生产入口：支持 UVICORN_WORKERS 覆盖默认 worker 数（轻量私有化建议 1~2）
set -eu

WORKERS="${UVICORN_WORKERS:-1}"
HOST="${UVICORN_HOST:-0.0.0.0}"
PORT="${UVICORN_PORT:-8000}"

exec uvicorn app.main:app --host "${HOST}" --port "${PORT}" --workers "${WORKERS}"
