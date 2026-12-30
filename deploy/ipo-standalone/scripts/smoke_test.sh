#!/usr/bin/env bash
# IPO 轻模式冷启动一键验收（可重复执行）
# 依赖：编排已启动（./scripts/deploy.sh），且已 bootstrap_db.sh
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
ENV_FILE="${ROOT_DIR}/.env"
BASE_URL="${BASE_URL:-}"
ADMIN_USER="${ADMIN_USER:-admin}"
ADMIN_PASSWORD="${ADMIN_PASSWORD:-admin123}"
ORIGIN="${ORIGIN:-}"

cd "${ROOT_DIR}"

if [[ -f "${ENV_FILE}" ]]; then
  # shellcheck disable=SC1091
  source "${ROOT_DIR}/scripts/_load_env.sh"
fi

# shellcheck disable=SC1091
source "${ROOT_DIR}/scripts/_compose.sh"

HTTP_PORT="${HTTP_PORT:-8080}"
BASE_URL="${BASE_URL:-http://127.0.0.1:${HTTP_PORT}}"
ORIGIN="${ORIGIN:-http://localhost:${HTTP_PORT}}"

pass=0
fail=0
skip=0

log() { printf '%s\n' "$*"; }
ok() { pass=$((pass + 1)); log "PASS  $*"; }
bad() { fail=$((fail + 1)); log "FAIL  $*"; }
note() { log "INFO  $*"; }

need_jq() {
  if ! command -v jq >/dev/null 2>&1; then
    note "未安装 jq，部分 JSON 断言将用 python3 替代"
  fi
}

json_get() {
  local expr="$1"
  python3 -c "import sys,json; d=json.load(sys.stdin); print(($expr))"
}

http_code() {
  local method="$1"; shift
  local url="$1"; shift
  curl -sS -o /tmp/ipo_smoke_body.json -w '%{http_code}' -X "${method}" "$@" "${url}"
}

assert_code() {
  local want="$1"
  local got="$2"
  local label="$3"
  if [[ "${got}" == "${want}" ]]; then
    ok "${label} -> ${got}"
  else
    bad "${label} -> ${got} (want ${want}); body=$(head -c 180 /tmp/ipo_smoke_body.json | tr '\n' ' ')"
  fi
}

need_jq

note "BASE_URL=${BASE_URL} network=${IPO_NETWORK_MODE:-unknown}"

# 1) 健康与运行时配置
code=$(http_code GET "${BASE_URL}/healthz")
assert_code 200 "${code}" "GET /healthz"

code=$(http_code GET "${BASE_URL}/health")
assert_code 200 "${code}" "GET /health"

code=$(http_code GET "${BASE_URL}/api/runtime-config")
assert_code 200 "${code}" "GET /api/runtime-config"
if grep -q 'ipo_standalone' /tmp/ipo_smoke_body.json; then
  ok "runtime-config deploy_mode=ipo_standalone"
else
  bad "runtime-config 缺少 ipo_standalone: $(head -c 200 /tmp/ipo_smoke_body.json)"
fi
if grep -q 'ipo-workpaper-hub' /tmp/ipo_smoke_body.json; then
  ok "runtime-config default_route 含 ipo-workpaper-hub"
else
  bad "runtime-config default_route 异常"
fi

code=$(http_code GET "${BASE_URL}/")
assert_code 200 "${code}" "GET / (nginx spa)"

# 2) 登录
code=$(http_code POST "${BASE_URL}/api/v1/auth/login" \
  -H 'Content-Type: application/x-www-form-urlencoded' \
  -H "Origin: ${ORIGIN}" \
  --data-urlencode "username=${ADMIN_USER}" \
  --data-urlencode "password=${ADMIN_PASSWORD}")
assert_code 200 "${code}" "POST /api/v1/auth/login"
TOKEN="$(python3 -c 'import json; print(json.load(open("/tmp/ipo_smoke_body.json")).get("access_token",""))')"
if [[ -z "${TOKEN}" ]]; then
  bad "登录未返回 access_token"
  log "总计 PASS=${pass} FAIL=${fail}"
  exit 1
fi
ok "拿到 JWT"

auth_get() {
  local url="$1"
  http_code GET "${url}" -H "Authorization: Bearer ${TOKEN}" -H "Origin: ${ORIGIN}"
}

# 3) IPO 八大模块核心读接口
declare -a READ_URLS=(
  "/api/v1/finance/erp-connector/meta"
  "/api/v1/finance/erp-connector/dashboard"
  "/api/v1/finance/revenue-compliance/dashboard"
  "/api/v1/margin-waterfall/redlight"
  "/api/v1/finance/inventory-compliance/summary"
  "/api/v1/timesheet-cost-rd-bridge/rates"
  "/api/v1/integrations/feishu/scenarios"
  "/api/v1/finance/ai-evidence/dashboard"
  "/api/v1/finance/voucher-evidence/dashboard"
  "/api/v1/finance/ipo-workpaper/dashboard"
  "/api/v1/system/external-audit/scopes"
  "/api/v1/system/external-audit/dashboard"
)
for path in "${READ_URLS[@]}"; do
  code=$(auth_get "${BASE_URL}${path}")
  if [[ "${code}" =~ ^5 ]]; then
    bad "GET ${path} -> ${code}"
  else
    assert_code 200 "${code}" "GET ${path}"
  fi
done

# 4) 外部审计签发 / 吊销闭环（需 Origin 以通过 CSRF）
code=$(http_code POST "${BASE_URL}/api/v1/system/external-audit/grants" \
  -H "Authorization: Bearer ${TOKEN}" \
  -H 'Content-Type: application/json' \
  -H "Origin: ${ORIGIN}" \
  -d '{"org_name":"Smoke CPA","intermediary_type":"CPA","visitor_name":"Auditor","visitor_email":"smoke-auditor@example.com","scopes":["revenue","inventory"],"days_valid":7,"mask_level":"STANDARD","remark":"smoke_test.sh"}')
assert_code 200 "${code}" "POST external-audit/grants"
GRANT_ID="$(python3 - <<'PY'
import json
d=json.load(open("/tmp/ipo_smoke_body.json"))
for path in [("data","grant","id"),("data","id"),("grant","id"),("id",)]:
    cur=d; ok=True
    for k in path:
        if isinstance(cur, dict) and k in cur:
            cur=cur[k]
        else:
            ok=False
            break
    if ok:
        print(cur)
        break
PY
)"
if [[ -z "${GRANT_ID}" ]]; then
  bad "签发响应缺少 grant id"
else
  ok "grant_id=${GRANT_ID}"
  code=$(http_code POST "${BASE_URL}/api/v1/system/external-audit/grants/${GRANT_ID}/revoke" \
    -H "Authorization: Bearer ${TOKEN}" \
    -H 'Content-Type: application/json' \
    -H "Origin: ${ORIGIN}" \
    -d '{"reason":"smoke_test.sh revoke"}')
  assert_code 200 "${code}" "POST external-audit/grants/{id}/revoke"
fi

# 5) 运维脚本（非破坏）
if [[ -x "${ROOT_DIR}/scripts/healthcheck.sh" ]]; then
  if MAX_WAIT=60 "${ROOT_DIR}/scripts/healthcheck.sh" >/tmp/ipo_healthcheck.out 2>&1; then
    ok "healthcheck.sh"
  else
    bad "healthcheck.sh"; tail -20 /tmp/ipo_healthcheck.out || true
  fi
fi
if [[ -x "${ROOT_DIR}/scripts/backup_db.sh" ]]; then
  if "${ROOT_DIR}/scripts/backup_db.sh" >/tmp/ipo_backup.out 2>&1; then
    ok "backup_db.sh"
  else
    bad "backup_db.sh"; tail -20 /tmp/ipo_backup.out || true
  fi
fi

log "----"
log "验收结果: PASS=${pass} FAIL=${fail}"
if (( fail > 0 )); then
  exit 1
fi
exit 0
