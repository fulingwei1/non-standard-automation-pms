#!/usr/bin/env bash
# PostgreSQL 逻辑备份（pg_dump）
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
COMPOSE_FILE="${ROOT_DIR}/docker-compose.private.yml"
ENV_FILE="${ROOT_DIR}/.env.private"

cd "${ROOT_DIR}"

if [[ ! -f "${ENV_FILE}" ]]; then
  echo "缺少 ${ENV_FILE}"
  exit 1
fi

# shellcheck disable=SC1090
set -a
source "${ENV_FILE}"
set +a

BACKUP_DIR="${BACKUP_DIR:-${ROOT_DIR}/backups}"
mkdir -p "${BACKUP_DIR}"
stamp="$(date +%Y%m%d_%H%M%S)"
outfile="${BACKUP_DIR}/pms_${POSTGRES_DB:-pms}_${stamp}.sql.gz"

echo "开始备份到 ${outfile}"
docker compose --env-file "${ENV_FILE}" -f "${COMPOSE_FILE}" exec -T db \
  pg_dump -U "${POSTGRES_USER:-pms}" -d "${POSTGRES_DB:-pms}" --clean --if-exists \
  | gzip -c > "${outfile}"

echo "备份完成：${outfile}"
ls -lh "${outfile}"
