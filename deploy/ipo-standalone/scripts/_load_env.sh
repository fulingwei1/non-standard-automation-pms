#!/usr/bin/env bash
# 按 docker compose 的 .env 语义逐行读取 KEY=VALUE，不交给 bash 执行。
# 兼容未加引号的含空格值（APP_BRAND_NAME）和 JSON 值（CORS_ORIGINS）。
# 调用前需设置 ENV_FILE；调用方已显式传入的同名环境变量优先（与 compose 一致）。

if [[ ! -f "${ENV_FILE:-}" ]]; then
  echo "未找到 ${ENV_FILE:-.env}，请先复制 .env.example 为 .env 并填写密钥。" >&2
  exit 1
fi

while IFS= read -r _line || [[ -n "${_line}" ]]; do
  _line="${_line%$'\r'}"
  [[ "${_line}" =~ ^[[:space:]]*(export[[:space:]]+)?([A-Za-z_][A-Za-z0-9_]*)[[:space:]]*=(.*)$ ]] || continue
  _key="${BASH_REMATCH[2]}"
  _value="${BASH_REMATCH[3]}"
  _value="${_value#"${_value%%[![:space:]]*}"}"
  _value="${_value%"${_value##*[![:space:]]}"}"
  if [[ "${_value}" =~ ^\"(.*)\"([[:space:]]+#.*)?$ || "${_value}" =~ ^\'(.*)\'([[:space:]]+#.*)?$ ]]; then
    _value="${BASH_REMATCH[1]}"
  else
    _value="${_value%%[[:space:]]#*}"
  fi
  if [[ -z "${!_key:-}" ]]; then
    export "${_key}=${_value}"
  fi
done < "${ENV_FILE}"
unset _line _key _value
