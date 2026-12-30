#!/usr/bin/env bash
# 停止 IPO 轻模式编排
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
ENV_FILE="${ROOT_DIR}/.env"

cd "${ROOT_DIR}"

if [[ ! -f "${ENV_FILE}" ]]; then
  echo "未找到 ${ENV_FILE}"
  exit 1
fi

# shellcheck disable=SC1091
source "${ROOT_DIR}/scripts/_load_env.sh"
# shellcheck disable=SC1091
source "${ROOT_DIR}/scripts/_compose.sh"

compose down
rm -f "${ROOT_DIR}/.nginx.host.rendered.conf"
echo "已停止 IPO 轻模式服务"
