#!/usr/bin/env bash
# 统一 docker compose 参数：支持 USE_HOST_NETWORK=1 启用 host 网络覆盖
# 调用前需设置 ROOT_DIR / ENV_FILE；导出 COMPOSE_ARGS 数组供其他脚本使用。

COMPOSE_FILE="${ROOT_DIR}/docker-compose.yml"
HOST_OVERRIDE="${ROOT_DIR}/docker-compose.host.yml"

COMPOSE_ARGS=(--env-file "${ENV_FILE}" -f "${COMPOSE_FILE}")

USE_HOST_NETWORK="${USE_HOST_NETWORK:-0}"
# 自动探测：若 bridge 跨容器不通则建议 host（也可显式 USE_HOST_NETWORK=1）
if [[ "${USE_HOST_NETWORK}" == "1" || "${USE_HOST_NETWORK}" == "true" ]]; then
  if [[ ! -f "${HOST_OVERRIDE}" ]]; then
    echo "缺少 ${HOST_OVERRIDE}" >&2
    return 1 2>/dev/null || exit 1
  fi
  COMPOSE_ARGS+=(-f "${HOST_OVERRIDE}")
  export IPO_NETWORK_MODE=host
  # 按 HTTP_PORT 渲染 host 模式 nginx listen
  HTTP_PORT="${HTTP_PORT:-8080}"
  sed "s/listen 8080;/listen ${HTTP_PORT};/" \
    "${ROOT_DIR}/nginx.host.conf" > "${ROOT_DIR}/.nginx.host.rendered.conf"
  # 挂载渲染后的配置：临时改写 override 中的挂载路径较复杂，直接覆盖 nginx.host.conf 旁文件
  # compose.host.yml 改为挂载 rendered 文件
else
  export IPO_NETWORK_MODE=bridge
fi

compose() {
  docker compose "${COMPOSE_ARGS[@]}" "$@"
}
