#!/usr/bin/env bash
# 私有化一键部署：构建前端 → 启动编排 → 健康检查
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
REPO_ROOT="$(cd "${ROOT_DIR}/../.." && pwd)"
COMPOSE_FILE="${ROOT_DIR}/docker-compose.private.yml"
ENV_FILE="${ROOT_DIR}/.env.private"

cd "${ROOT_DIR}"

if [[ ! -f "${ENV_FILE}" ]]; then
  echo "未找到 ${ENV_FILE}，请先复制 .env.private.example 为 .env.private 并填写密钥。"
  exit 1
fi

# shellcheck disable=SC1090
set -a
source "${ENV_FILE}"
set +a

echo "==> 构建前端静态资源"
if [[ -d "${REPO_ROOT}/frontend" ]]; then
  (
    cd "${REPO_ROOT}/frontend"
    if command -v pnpm >/dev/null 2>&1; then
      pnpm install --frozen-lockfile || pnpm install
      pnpm run build
    elif command -v npm >/dev/null 2>&1; then
      npm ci || npm install
      npm run build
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

echo "==> 拉取/构建并启动私有化编排"
docker compose --env-file "${ENV_FILE}" -f "${COMPOSE_FILE}" up -d --build

echo "==> 等待健康检查"
"${ROOT_DIR}/scripts/healthcheck.sh"

echo "==> 部署完成。访问 http://localhost:${HTTP_PORT:-8080}"
echo "    API 文档（若开启）: http://localhost:${HTTP_PORT:-8080}/docs"
