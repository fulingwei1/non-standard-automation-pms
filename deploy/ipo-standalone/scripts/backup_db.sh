#!/usr/bin/env bash
# PostgreSQL 逻辑备份（pg_dump）
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
ENV_FILE="${ROOT_DIR}/.env"

cd "${ROOT_DIR}"

if [[ ! -f "${ENV_FILE}" ]]; then
  echo "缺少 ${ENV_FILE}"
  exit 1
fi

# shellcheck disable=SC1091
source "${ROOT_DIR}/scripts/_load_env.sh"
# shellcheck disable=SC1091
source "${ROOT_DIR}/scripts/_compose.sh"

BACKUP_DIR="${BACKUP_DIR:-${ROOT_DIR}/backups}"
mkdir -p "${BACKUP_DIR}"
stamp="$(date +%Y%m%d_%H%M%S)"
outfile="${BACKUP_DIR}/ipo_${POSTGRES_DB:-ipo}_${stamp}.sql.gz"

echo "开始备份到 ${outfile}"
compose exec -T db \
  pg_dump -U "${POSTGRES_USER:-ipo}" -d "${POSTGRES_DB:-ipo}" --clean --if-exists \
  | gzip -c > "${outfile}"

echo "备份完成：${outfile}"
ls -lh "${outfile}"
