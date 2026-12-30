#!/usr/bin/env bash
# 安全加载 .env：支持 KEY="value with spaces" / KEY=plain
# 由同目录其他脚本 source 使用；调用前需设置 ENV_FILE。
# shellcheck disable=SC1090

if [[ -z "${ENV_FILE:-}" ]]; then
  echo "_load_env.sh: ENV_FILE 未设置" >&2
  return 1 2>/dev/null || exit 1
fi

if [[ ! -f "${ENV_FILE}" ]]; then
  echo "_load_env.sh: 未找到 ${ENV_FILE}" >&2
  return 1 2>/dev/null || exit 1
fi

set -a
# 使用 bash source；.env 中含空格的值须加引号（见 .env.example）
# shellcheck source=/dev/null
source "${ENV_FILE}"
set +a
