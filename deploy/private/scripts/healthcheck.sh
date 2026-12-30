#!/usr/bin/env bash
# 检查私有化编排各服务健康状态
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
COMPOSE_FILE="${ROOT_DIR}/docker-compose.private.yml"
ENV_FILE="${ROOT_DIR}/.env.private"
MAX_WAIT="${MAX_WAIT:-120}"

cd "${ROOT_DIR}"

if [[ -f "${ENV_FILE}" ]]; then
  # shellcheck disable=SC1090
  set -a
  source "${ENV_FILE}"
  set +a
fi

HTTP_PORT="${HTTP_PORT:-8080}"
deadline=$((SECONDS + MAX_WAIT))

echo "等待服务就绪（最长 ${MAX_WAIT}s）..."
while (( SECONDS < deadline )); do
  if docker compose --env-file "${ENV_FILE}" -f "${COMPOSE_FILE}" ps --format json 2>/dev/null | grep -q '"Health":"healthy"'; then
    if curl -fsS "http://127.0.0.1:${HTTP_PORT}/healthz" >/dev/null 2>&1 \
      || curl -fsS "http://127.0.0.1:${HTTP_PORT}/health" >/dev/null 2>&1; then
      echo "健康检查通过"
      docker compose --env-file "${ENV_FILE}" -f "${COMPOSE_FILE}" ps
      exit 0
    fi
  fi
  sleep 3
done

echo "健康检查超时，当前状态："
docker compose --env-file "${ENV_FILE}" -f "${COMPOSE_FILE}" ps || true
exit 1
