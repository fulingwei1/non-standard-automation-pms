#!/usr/bin/env bash
# 从 gzip SQL 备份恢复 PostgreSQL
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
COMPOSE_FILE="${ROOT_DIR}/docker-compose.private.yml"
ENV_FILE="${ROOT_DIR}/.env.private"

cd "${ROOT_DIR}"

if [[ $# -lt 1 ]]; then
  echo "用法: $0 <backup.sql.gz>"
  exit 1
fi

BACKUP_FILE="$1"
if [[ ! -f "${BACKUP_FILE}" ]]; then
  echo "备份文件不存在: ${BACKUP_FILE}"
  exit 1
fi

if [[ ! -f "${ENV_FILE}" ]]; then
  echo "缺少 ${ENV_FILE}"
  exit 1
fi

# shellcheck disable=SC1090
set -a
source "${ENV_FILE}"
set +a

echo "警告：即将覆盖数据库 ${POSTGRES_DB:-pms}"
read -r -p "输入 YES 继续: " confirm
if [[ "${confirm}" != "YES" ]]; then
  echo "已取消"
  exit 1
fi

echo "停止后端以避免写入冲突..."
docker compose --env-file "${ENV_FILE}" -f "${COMPOSE_FILE}" stop backend || true

echo "恢复中..."
gunzip -c "${BACKUP_FILE}" | docker compose --env-file "${ENV_FILE}" -f "${COMPOSE_FILE}" exec -T db \
  psql -U "${POSTGRES_USER:-pms}" -d "${POSTGRES_DB:-pms}"

echo "启动后端..."
docker compose --env-file "${ENV_FILE}" -f "${COMPOSE_FILE}" start backend

echo "恢复完成"
"${ROOT_DIR}/scripts/healthcheck.sh"
