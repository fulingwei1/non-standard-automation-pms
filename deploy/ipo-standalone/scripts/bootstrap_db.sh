#!/usr/bin/env bash
# 数据库初始化（幂等）：迁移 + 结构校验 + 基线数据 + 绑定租户的管理员
# 用法：
#   ./scripts/bootstrap_db.sh                 # 完整初始化，首次需 ADMIN_PASSWORD
#   ./scripts/bootstrap_db.sh --migrate-only  # 仅迁移与结构校验
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
COMPOSE_FILE="${ROOT_DIR}/docker-compose.yml"
ENV_FILE="${ROOT_DIR}/.env"

cd "${ROOT_DIR}"
# shellcheck disable=SC1091
source "${ROOT_DIR}/scripts/_load_env.sh"

export ADMIN_USER="${ADMIN_USER:-admin}"
export ADMIN_PASSWORD="${ADMIN_PASSWORD:-}"
export TENANT_CODE="${TENANT_CODE:-DEFAULT}"

# 使用一次性容器，后端未启动时也能执行；-e 只传变量名，避免密码出现在命令行
docker compose --env-file "${ENV_FILE}" -f "${COMPOSE_FILE}" \
  run --rm --no-deps -T -e ADMIN_USER -e ADMIN_PASSWORD -e TENANT_CODE \
  backend python scripts/bootstrap_ipo_standalone.py "$@"
