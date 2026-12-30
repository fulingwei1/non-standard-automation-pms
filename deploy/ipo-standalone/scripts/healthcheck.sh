#!/usr/bin/env bash
# 检查 IPO 轻模式编排健康状态
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
COMPOSE_FILE="${ROOT_DIR}/docker-compose.yml"
ENV_FILE="${ROOT_DIR}/.env"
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
      # 额外校验运行时配置
      if curl -fsS "http://127.0.0.1:${HTTP_PORT}/api/runtime-config" 2>/dev/null | grep -q 'ipo_standalone'; then
        echo "runtime-config: deploy_mode=ipo_standalone ✓"
      else
        echo "警告：/api/runtime-config 未返回 ipo_standalone（请检查 APP_DEPLOY_MODE）"
      fi
      docker compose --env-file "${ENV_FILE}" -f "${COMPOSE_FILE}" ps
      exit 0
    fi
  fi
  sleep 3
done

echo "健康检查超时，当前状态："
docker compose --env-file "${ENV_FILE}" -f "${COMPOSE_FILE}" ps || true
exit 1
