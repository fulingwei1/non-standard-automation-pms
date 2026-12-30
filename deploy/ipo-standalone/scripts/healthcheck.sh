#!/usr/bin/env bash
# 检查 IPO 轻模式编排健康状态
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
ENV_FILE="${ROOT_DIR}/.env"
# 后端路由导入较重，冷启动可能超过 2 分钟
MAX_WAIT="${MAX_WAIT:-300}"

cd "${ROOT_DIR}"

if [[ -f "${ENV_FILE}" ]]; then
  # shellcheck disable=SC1091
  source "${ROOT_DIR}/scripts/_load_env.sh"
fi

# shellcheck disable=SC1091
source "${ROOT_DIR}/scripts/_compose.sh"

HTTP_PORT="${HTTP_PORT:-8080}"
deadline=$((SECONDS + MAX_WAIT))

echo "等待服务就绪（最长 ${MAX_WAIT}s，network=${IPO_NETWORK_MODE}）..."
while (( SECONDS < deadline )); do
  if curl -fsS "http://127.0.0.1:${HTTP_PORT}/healthz" >/dev/null 2>&1 \
    || curl -fsS "http://127.0.0.1:${HTTP_PORT}/health" >/dev/null 2>&1; then
    echo "健康检查通过"
    if curl -fsS "http://127.0.0.1:${HTTP_PORT}/api/runtime-config" 2>/dev/null | grep -q 'ipo_standalone'; then
      echo "runtime-config: deploy_mode=ipo_standalone ✓"
    else
      echo "警告：/api/runtime-config 未返回 ipo_standalone（请检查 APP_DEPLOY_MODE）"
    fi
    compose ps || true
    exit 0
  fi
  sleep 3
done

echo "健康检查超时，当前状态："
compose ps || true
docker logs ipo-standalone-backend --tail 80 2>/dev/null || true
exit 1
