#!/usr/bin/env bash
# 一键真浏览器验收：临时 SQLite 后端 + Vite 开发服（带 /api 代理）+ Playwright 冒烟
# 用法：
#   ./scripts/run_browser_verification.sh
#   RECORD_VIDEO=1 ./scripts/run_browser_verification.sh
#   APP_DEPLOY_MODE=ipo_standalone RECORD_VIDEO=1 ./scripts/run_browser_verification.sh
#   VERIFY_DEPLOY_MODE=ipo_standalone ./scripts/run_browser_verification.sh
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"

DEPLOY_MODE="$(echo "${APP_DEPLOY_MODE:-${VERIFY_DEPLOY_MODE:-full}}" | tr '[:upper:]' '[:lower:]')"
if [[ "${DEPLOY_MODE}" != "full" && "${DEPLOY_MODE}" != "ipo_standalone" ]]; then
  echo "Unsupported APP_DEPLOY_MODE/VERIFY_DEPLOY_MODE=${DEPLOY_MODE} (use full|ipo_standalone)"
  exit 2
fi

if [[ "${DEPLOY_MODE}" == "ipo_standalone" ]]; then
  DEFAULT_ARTIFACTS="${ROOT}/artifacts/verify-pms-ipo-standalone"
  DEFAULT_DB="${ROOT}/artifacts/verify-pms-ipo-standalone/pms-verify.db"
  DEFAULT_BACKEND_PORT=8003
  DEFAULT_FRONTEND_PORT=5174
else
  DEFAULT_ARTIFACTS="${ROOT}/artifacts/verify-pms"
  DEFAULT_DB="${ROOT}/artifacts/verify-pms/pms-verify.db"
  DEFAULT_BACKEND_PORT=8002
  DEFAULT_FRONTEND_PORT=5173
fi

ARTIFACTS_DIR="${VERIFY_ARTIFACTS_DIR:-$DEFAULT_ARTIFACTS}"
VERIFY_DB="${VERIFY_DB:-$DEFAULT_DB}"
BACKEND_PORT="${VERIFY_BACKEND_PORT:-$DEFAULT_BACKEND_PORT}"
FRONTEND_PORT="${VERIFY_FRONTEND_PORT:-$DEFAULT_FRONTEND_PORT}"
BASE_URL="http://127.0.0.1:${FRONTEND_PORT}"
RECORD_VIDEO="${RECORD_VIDEO:-0}"

BACKEND_PID=""
FRONTEND_PID=""

cleanup() {
  set +e
  if [[ -n "${FRONTEND_PID}" ]] && kill -0 "${FRONTEND_PID}" 2>/dev/null; then
    kill "${FRONTEND_PID}" 2>/dev/null || true
    wait "${FRONTEND_PID}" 2>/dev/null || true
  fi
  if [[ -n "${BACKEND_PID}" ]] && kill -0 "${BACKEND_PID}" 2>/dev/null; then
    kill "${BACKEND_PID}" 2>/dev/null || true
    wait "${BACKEND_PID}" 2>/dev/null || true
  fi
  # 兜底：按端口清理本脚本拉起的进程
  if command -v lsof >/dev/null 2>&1; then
    for port in "${BACKEND_PORT}" "${FRONTEND_PORT}"; do
      pids="$(lsof -t -iTCP:"${port}" -sTCP:LISTEN 2>/dev/null || true)"
      if [[ -n "${pids}" ]]; then
        # shellcheck disable=SC2086
        kill ${pids} 2>/dev/null || true
      fi
    done
  fi
}
trap cleanup EXIT

mkdir -p "${ARTIFACTS_DIR}/screenshots" "${ARTIFACTS_DIR}/reports" "${ARTIFACTS_DIR}/videos"

export PYTHONPATH="${ROOT}${PYTHONPATH:+:$PYTHONPATH}"
export SQLITE_DB_PATH="${VERIFY_DB}"
export DATABASE_URL="sqlite:///${VERIFY_DB}"
export DEBUG=true
export ENABLE_SCHEDULER=false
export REDIS_URL="${REDIS_URL:-}"
export RATE_LIMIT_ENABLED=false
export STRICT_API_ROUTER="${STRICT_API_ROUTER:-false}"
export SECRET_KEY="${SECRET_KEY:-verify-pms-local-secret-key-32chars-min}"
export APP_DEPLOY_MODE="${DEPLOY_MODE}"

if [[ -n "${APP_BRAND_NAME:-}" ]]; then
  export APP_BRAND_NAME
fi

if [[ "${VERIFY_SKIP_DB_INIT:-0}" == "1" && -f "${VERIFY_DB}" ]]; then
  echo "==> [verify-pms] reuse existing SQLite (VERIFY_SKIP_DB_INIT=1): ${VERIFY_DB}"
else
  rm -f "${VERIFY_DB}" "${VERIFY_DB}-journal" "${VERIFY_DB}-wal" "${VERIFY_DB}-shm"
  echo "==> [verify-pms] init temp SQLite: ${VERIFY_DB}"
  python3 scripts/init_db.py
fi

# Platform superuser is seeded without tenant_id; tenant-scoped boards (margin waterfall,
# kit readiness, etc.) require a company context. Bind admin to a demo/default tenant for smoke.
echo "==> [verify-pms] bind admin -> demo tenant for board smoke"
python3 - <<'PY'
import sqlite3
import os
db = os.environ["SQLITE_DB_PATH"]
con = sqlite3.connect(db)
cur = con.cursor()
row = cur.execute(
    "SELECT id, tenant_code FROM tenants WHERE tenant_code IN (?, ?) ORDER BY CASE tenant_code WHEN ? THEN 0 ELSE 1 END LIMIT 1",
    ("LOCAL_DEMO", "DEFAULT", "LOCAL_DEMO"),
).fetchone()
if not row:
    row = cur.execute("SELECT id, tenant_code FROM tenants ORDER BY id ASC LIMIT 1").fetchone()
if not row:
    raise SystemExit("no tenant row after init_db; cannot bind admin")
tid = int(row[0])
code = row[1]
cur.execute(
    "UPDATE users SET tenant_id = ?, is_tenant_admin = 1 WHERE username = ?",
    (tid, "admin"),
)
con.commit()
con.close()
print(f"    admin.tenant_id={tid} ({code})")
PY

echo "==> [verify-pms] start backend :${BACKEND_PORT} (APP_DEPLOY_MODE=${DEPLOY_MODE})"
python3 -m uvicorn app.main:app --host 127.0.0.1 --port "${BACKEND_PORT}" >"${ARTIFACTS_DIR}/backend.log" 2>&1 &
BACKEND_PID=$!

echo "==> [verify-pms] wait backend health (startup may seed permissions, up to 6 min)"
BACKEND_WAIT_SECS="${VERIFY_BACKEND_WAIT_SECS:-360}"
for i in $(seq 1 "${BACKEND_WAIT_SECS}"); do
  if curl -sf "http://127.0.0.1:${BACKEND_PORT}/health" >/dev/null 2>&1 \
    || curl -sf "http://127.0.0.1:${BACKEND_PORT}/api/health" >/dev/null 2>&1 \
    || curl -sf "http://127.0.0.1:${BACKEND_PORT}/docs" >/dev/null 2>&1; then
    echo "    backend ready (${i}s)"
    break
  fi
  if ! kill -0 "${BACKEND_PID}" 2>/dev/null; then
    echo "backend exited early; log:"
    tail -n 80 "${ARTIFACTS_DIR}/backend.log" || true
    exit 1
  fi
  if [[ "$i" -eq "${BACKEND_WAIT_SECS}" ]]; then
    echo "backend health timeout; log:"
    tail -n 120 "${ARTIFACTS_DIR}/backend.log" || true
    exit 1
  fi
  # 每 15s 打点，避免长时间无输出
  if (( i % 15 == 0 )); then
    echo "    still waiting backend... ${i}s"
  fi
  sleep 1
done

# Smoke-check runtime-config matches requested deploy mode
echo "==> [verify-pms] check /api/runtime-config deploy_mode=${DEPLOY_MODE}"
CFG_JSON="$(curl -sf "http://127.0.0.1:${BACKEND_PORT}/api/runtime-config" || true)"
if [[ -z "${CFG_JSON}" ]]; then
  echo "runtime-config unreachable; log:"
  tail -n 80 "${ARTIFACTS_DIR}/backend.log" || true
  exit 1
fi
echo "    ${CFG_JSON}" | head -c 400
echo
if ! echo "${CFG_JSON}" | grep -q "\"deploy_mode\":\"${DEPLOY_MODE}\""; then
  echo "runtime-config deploy_mode mismatch (expected ${DEPLOY_MODE})"
  exit 1
fi

echo "==> [verify-pms] ensure frontend deps + chromium"
cd "${ROOT}/frontend"
if [[ ! -d node_modules ]]; then
  pnpm install
fi
if ! pnpm exec playwright --version >/dev/null 2>&1; then
  pnpm install
fi
pnpm exec playwright install chromium >/dev/null

echo "==> [verify-pms] start vite dev (proxy -> :${BACKEND_PORT}) :${FRONTEND_PORT}"
# VITE_DEPLOY_MODE 与后端对齐，保证后端瞬时不可达时前端兜底仍正确
VITE_BACKEND_PORT="${BACKEND_PORT}" \
  VITE_DEPLOY_MODE="${DEPLOY_MODE}" \
  pnpm exec vite --host 127.0.0.1 --port "${FRONTEND_PORT}" --strictPort \
  >"${ARTIFACTS_DIR}/frontend.log" 2>&1 &
FRONTEND_PID=$!

echo "==> [verify-pms] wait frontend"
FRONTEND_WAIT_SECS="${VERIFY_FRONTEND_WAIT_SECS:-120}"
for i in $(seq 1 "${FRONTEND_WAIT_SECS}"); do
  if curl -sf "${BASE_URL}/login" >/dev/null 2>&1 || curl -sf "${BASE_URL}/" >/dev/null 2>&1; then
    echo "    frontend ready (${i}s)"
    break
  fi
  if ! kill -0 "${FRONTEND_PID}" 2>/dev/null; then
    echo "frontend exited early; log:"
    tail -n 80 "${ARTIFACTS_DIR}/frontend.log" || true
    exit 1
  fi
  if [[ "$i" -eq "${FRONTEND_WAIT_SECS}" ]]; then
    echo "frontend timeout; log:"
    tail -n 80 "${ARTIFACTS_DIR}/frontend.log" || true
    exit 1
  fi
  sleep 1
done

echo "==> [verify-pms] warm vite entry (avoid first-nav cold compile timeout)"
curl -sf "${BASE_URL}/login" >/dev/null || true
curl -sf "${BASE_URL}/src/main.jsx" >/dev/null || true
# Give Tailwind/Vite a beat to finish first CSS/module compile
sleep 2

echo "==> [verify-pms] run Playwright acceptance (mode=${DEPLOY_MODE}, RECORD_VIDEO=${RECORD_VIDEO})"
export VERIFY_BASE_URL="${BASE_URL}"
export VERIFY_ARTIFACTS_DIR="${ARTIFACTS_DIR}"
export RECORD_VIDEO
export APP_DEPLOY_MODE="${DEPLOY_MODE}"
export VERIFY_DEPLOY_MODE="${DEPLOY_MODE}"

set +e
pnpm exec playwright test --config=playwright.verify.config.js
TEST_EXIT=$?
set -e

# Collect videos into artifacts/videos for easy browsing
if [[ "${RECORD_VIDEO}" == "1" ]]; then
  find "${ARTIFACTS_DIR}/test-results" -type f -name "*.webm" -print0 2>/dev/null \
    | while IFS= read -r -d "" f; do
        cp -f "$f" "${ARTIFACTS_DIR}/videos/" 2>/dev/null || true
      done
fi

cd "${ROOT}"
if [[ "${TEST_EXIT}" -eq 0 ]]; then
  echo "✅ verify-pms PASS (mode=${DEPLOY_MODE}) — evidence: ${ARTIFACTS_DIR}"
  if [[ -f "${ARTIFACTS_DIR}/reports/acceptance-report.json" ]]; then
    echo "---- acceptance-report.json ----"
    cat "${ARTIFACTS_DIR}/reports/acceptance-report.json"
    echo
  fi
else
  echo "❌ verify-pms FAIL (mode=${DEPLOY_MODE}, exit ${TEST_EXIT}) — see ${ARTIFACTS_DIR}"
  tail -n 40 "${ARTIFACTS_DIR}/backend.log" || true
  tail -n 40 "${ARTIFACTS_DIR}/frontend.log" || true
fi
exit "${TEST_EXIT}"
