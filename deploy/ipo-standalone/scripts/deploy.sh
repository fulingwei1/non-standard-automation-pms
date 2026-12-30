#!/usr/bin/env bash
# IPO 轻模式一键部署：构建前端（注入 VITE_DEPLOY_MODE）→ 启动编排 → 健康检查
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
REPO_ROOT="$(cd "${ROOT_DIR}/../.." && pwd)"
COMPOSE_FILE="${ROOT_DIR}/docker-compose.yml"
ENV_FILE="${ROOT_DIR}/.env"

cd "${ROOT_DIR}"

if [[ ! -f "${ENV_FILE}" ]]; then
  echo "未找到 ${ENV_FILE}，请先复制 .env.example 为 .env 并填写密钥。"
  exit 1
fi

# shellcheck disable=SC1090
set -a
source "${ENV_FILE}"
set +a

export APP_DEPLOY_MODE="${APP_DEPLOY_MODE:-ipo_standalone}"
export VITE_DEPLOY_MODE="${VITE_DEPLOY_MODE:-ipo_standalone}"
export APP_BRAND_NAME="${APP_BRAND_NAME:-序川科技 · AI IPO 合规与尽调平台}"

echo "==> 构建前端静态资源（VITE_DEPLOY_MODE=${VITE_DEPLOY_MODE}）"
if [[ -d "${REPO_ROOT}/frontend" ]]; then
  (
    cd "${REPO_ROOT}/frontend"
    if command -v pnpm >/dev/null 2>&1; then
      pnpm install --frozen-lockfile || pnpm install
      VITE_DEPLOY_MODE="${VITE_DEPLOY_MODE}" pnpm run build
    elif command -v npm >/dev/null 2>&1; then
      npm ci || npm install
      VITE_DEPLOY_MODE="${VITE_DEPLOY_MODE}" npm run build
    else
      echo "未找到 pnpm/npm，无法构建前端"
      exit 1
    fi
  )
else
  echo "警告：未找到 frontend 目录，跳过前端构建（需已有 dist）"
fi

if [[ ! -d "${REPO_ROOT}/frontend/dist" ]]; then
  echo "错误：frontend/dist 不存在，无法启动 Nginx 静态服务"
  exit 1
fi

echo "==> 拉取/构建并启动 IPO 轻模式编排"
docker compose --env-file "${ENV_FILE}" -f "${COMPOSE_FILE}" up -d --build

echo "==> 等待健康检查"
"${ROOT_DIR}/scripts/healthcheck.sh"

echo "==> 部署完成。访问 http://localhost:${HTTP_PORT:-8080}"
echo "    登录后默认进入：/finance/ipo-workpaper-hub"
echo "    运行时配置：http://localhost:${HTTP_PORT:-8080}/api/runtime-config"
