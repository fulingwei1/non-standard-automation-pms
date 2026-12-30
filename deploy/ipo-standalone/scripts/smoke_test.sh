#!/usr/bin/env bash
# IPO 轻模式一键验收（可重复执行）
# 用法：
#   ADMIN_PASSWORD=xxx ./scripts/smoke_test.sh          # 验收已启动的服务
#   ADMIN_PASSWORD=xxx ./scripts/smoke_test.sh --deploy # 先执行 deploy.sh + bootstrap_db.sh 再验收
# 可选：BASE_URL、ORIGIN、ADMIN_USER、SKIP_BACKUP=1
# 每次执行会签发并立即吊销一条外部审计授权，库中会留下该条已吊销记录。
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
ENV_FILE="${ROOT_DIR}/.env"

cd "${ROOT_DIR}"
# shellcheck disable=SC1091
source "${ROOT_DIR}/scripts/_load_env.sh"

ADMIN_USER="${ADMIN_USER:-admin}"
if [[ -z "${ADMIN_PASSWORD:-}" ]]; then
  echo "请通过 ADMIN_PASSWORD 提供 ${ADMIN_USER} 的密码" >&2
  exit 1
fi
export ADMIN_PASSWORD

case "${1:-}" in
  "") ;;
  --deploy)
    "${ROOT_DIR}/scripts/deploy.sh"
    "${ROOT_DIR}/scripts/bootstrap_db.sh"
    ;;
  *)
    echo "用法: $0 [--deploy]" >&2
    exit 2
    ;;
esac

HTTP_PORT="${HTTP_PORT:-8080}"
BASE_URL="${BASE_URL:-http://127.0.0.1:${HTTP_PORT}}"
# 写请求的 Origin 必须在 CORS_ORIGINS 白名单内，默认取第一项
ORIGIN="${ORIGIN:-$(printf '%s' "${CORS_ORIGINS:-}" | grep -oE 'https?://[^", ]+' | head -1 || true)}"
ORIGIN="${ORIGIN:-http://localhost:${HTTP_PORT}}"
EXPECTED_BRAND="${APP_BRAND_NAME:-序川科技 · AI IPO 合规与尽调平台}"
API="${BASE_URL}/api/v1"
AUDIT="${API}/system/external-audit"

WORK_DIR="$(mktemp -d)"
trap 'rm -rf "${WORK_DIR:?}"' EXIT
BODY="${WORK_DIR}/body"

pass=0
fail=0
ok() { pass=$((pass + 1)); echo "PASS  $*"; }
bad() { fail=$((fail + 1)); echo "FAIL  $*"; }
summary() {
  echo "----"
  echo "验收结果: PASS=${pass} FAIL=${fail}"
  (( fail == 0 )) || exit 1
}

# request METHOD URL [curl 参数...] → 设置 CODE，响应体写入 BODY
request() {
  local method="$1" url="$2"
  shift 2
  : > "${BODY}"
  CODE="$(curl -sS --max-time 120 -o "${BODY}" -w '%{http_code}' -X "${method}" "$@" "${url}" || true)"
}

# json_get a.b.c → 取响应字段，缺失时输出空串
json_get() {
  python3 -c '
import json, sys
try:
    cur = json.load(open(sys.argv[1], encoding="utf-8"))
    for key in sys.argv[2].split("."):
        cur = cur[key]
    sys.stdout.buffer.write(str(cur).encode("utf-8"))
except (OSError, ValueError, KeyError, TypeError):
    pass
' "${BODY}" "$1"
}

expect_code() {
  if [[ "${CODE}" == "$1" ]]; then
    ok "$2 -> ${CODE}"
  else
    bad "$2 -> ${CODE}（期望 $1）$(head -c 200 "${BODY}" | tr '\n' ' ')"
  fi
}

expect_field() {
  local got
  got="$(json_get "$1")"
  if [[ "${got}" == "$2" ]]; then ok "$1=$2"; else bad "$1=${got}（期望 $2）"; fi
}

check_entry() {
  request GET "${BASE_URL}/healthz"
  expect_code 200 "GET /healthz"
  request GET "${BASE_URL}/health"
  expect_code 200 "GET /health"
  expect_field dependencies.database.status up
  expect_field dependencies.redis.status up

  request GET "${BASE_URL}/api/runtime-config"
  expect_code 200 "GET /api/runtime-config"
  expect_field deploy_mode ipo_standalone
  expect_field brand_name "${EXPECTED_BRAND}"
  expect_field default_route /finance/ipo-workpaper-hub

  request GET "${BASE_URL}/"
  expect_code 200 "GET /"
  local asset
  asset="$(grep -oE '/assets/[^"]+\.js' "${BODY}" | head -1 || true)"
  if [[ -n "${asset}" ]]; then
    request GET "${BASE_URL}${asset}"
    expect_code 200 "GET 前端入口脚本"
  else
    bad "首页未引用前端入口脚本"
  fi
  request GET "${BASE_URL}/finance/ipo-workpaper-hub"
  expect_code 200 "GET /finance/ipo-workpaper-hub（SPA 回退）"
}

login() {
  request POST "${API}/auth/login" \
    --data-urlencode "username=${ADMIN_USER}" \
    --data-urlencode "password=${ADMIN_PASSWORD}"
  expect_code 200 "POST /auth/login"
  TOKEN="$(json_get access_token)"
  if [[ -z "${TOKEN}" ]]; then
    bad "登录未返回 access_token"
    summary
  fi
}

auth_get() { request GET "$1" -H "Authorization: Bearer ${TOKEN}"; }
auth_post() {
  request POST "$1" -H "Authorization: Bearer ${TOKEN}" -H "Origin: ${ORIGIN}" \
    -H 'Content-Type: application/json' -d "$2"
}

check_modules() {
  local path
  for path in \
    /auth/me \
    /auth/permissions \
    /finance/erp-connector/dashboard \
    /finance/revenue-compliance/dashboard \
    /margin-waterfall/redlight \
    /finance/inventory-compliance/summary \
    "/timesheet-cost-rd-bridge/monthly?period=$(date +%Y-%m)" \
    "/timesheet-cost-rd-bridge/ledger?period=$(date +%Y-%m)" \
    /integrations/feishu/scenarios \
    /finance/ai-evidence/dashboard \
    /finance/voucher-evidence/dashboard \
    /finance/ipo-workpaper/dashboard \
    /finance/ipo-workpaper/findings \
    /system/external-audit/dashboard; do
    auth_get "${API}${path}"
    expect_code 200 "GET ${path}"
  done
}

check_external_audit() {
  auth_post "${AUDIT}/grants" '{"org_name":"Smoke CPA","intermediary_type":"CPA","visitor_name":"Smoke Auditor","visitor_email":"smoke-auditor@example.com","scopes":["revenue","inventory"],"days_valid":1,"mask_level":"STANDARD","remark":"smoke_test.sh"}'
  expect_code 200 "签发外部审计授权"
  local grant_id audit_token
  grant_id="$(json_get data.grant.id)"
  audit_token="$(json_get data.raw_token)"
  if [[ -z "${grant_id}" ]]; then
    bad "签发响应缺少授权 ID"
    return
  fi

  request GET "${AUDIT}/portal/me" -H "X-External-Audit-Token: ${audit_token}"
  expect_code 200 "外部令牌访问 portal/me"

  auth_post "${AUDIT}/grants/${grant_id}/revoke" '{"reason":"smoke_test.sh"}'
  expect_code 200 "吊销外部审计授权"
  expect_field data.status REVOKED

  request GET "${AUDIT}/portal/me" -H "X-External-Audit-Token: ${audit_token}"
  if [[ "${CODE}" == "401" || "${CODE}" == "403" ]]; then
    ok "吊销后外部令牌被拒绝 -> ${CODE}"
  else
    bad "吊销后外部令牌访问 -> ${CODE}（期望 401/403）"
  fi
}

run_script() {
  if "$@" > "${WORK_DIR}/out" 2>&1; then
    ok "$(basename "$1")"
  else
    bad "$(basename "$1")"
    tail -20 "${WORK_DIR}/out"
  fi
}

echo "INFO  BASE_URL=${BASE_URL} ORIGIN=${ORIGIN}"
check_entry
login
check_modules
check_external_audit

MAX_WAIT=30 run_script "${ROOT_DIR}/scripts/healthcheck.sh"
if [[ "${SKIP_BACKUP:-0}" != "1" ]]; then
  # 备份写到临时目录，避免每次验收堆积备份文件
  BACKUP_DIR="${WORK_DIR}/backups" run_script "${ROOT_DIR}/scripts/backup_db.sh"
fi
summary
