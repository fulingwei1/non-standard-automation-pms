# 非标自动化 PMS — 本地质量门禁与真浏览器验收
# 用法：make help

.PHONY: help guard-all guard-tenant guard-hygiene guard-permission guard-ghost \
	guard-ai-mock guard-router guard-stub test-guards verify-pms verify-pms-record \
	verify-ipo-standalone verify-ipo-standalone-record \
	lint-app frontend-build frontend-test quality

ROOT := $(dir $(abspath $(lastword $(MAKEFILE_LIST))))

help:
	@echo "Targets:"
	@echo "  make guard-all            运行全部 scripts/ci_guard_*.py"
	@echo "  make guard-tenant         租户隔离棘轮"
	@echo "  make guard-hygiene        代码卫生（单号反模式 + forbid 单测棘轮）"
	@echo "  make test-guards          pytest tests/unit/test_ci_guard_*.py"
	@echo "  make verify-pms           真浏览器验收 full 模式（临时 SQLite）"
	@echo "  make verify-pms-record    同上并 RECORD_VIDEO=1 录屏"
	@echo "  make verify-ipo-standalone         ipo_standalone 轻模式真浏览器验收"
	@echo "  make verify-ipo-standalone-record  同上并 RECORD_VIDEO=1 录屏"
	@echo "  make quality              ruff + 关键守卫 + frontend build/test（不含浏览器）"

guard-permission:
	python3 scripts/ci_guard_permission_coverage.py

guard-ghost:
	python3 scripts/ci_guard_ghost_tables.py

guard-ai-mock:
	python3 scripts/ci_guard_ai_mock.py

guard-router:
	python3 scripts/ci_guard_router_strict.py

guard-stub:
	python3 scripts/ci_guard_stub_defaults.py

guard-tenant:
	python3 scripts/ci_guard_tenant_isolation.py

guard-hygiene:
	python3 scripts/ci_guard_code_hygiene.py

guard-all: guard-permission guard-ghost guard-ai-mock guard-router guard-stub guard-tenant guard-hygiene

test-guards:
	PYTHONPATH=. python3 -m pytest tests/unit/test_ci_guard_*.py -q --tb=short

verify-pms:
	bash scripts/run_browser_verification.sh

verify-pms-record:
	RECORD_VIDEO=1 bash scripts/run_browser_verification.sh

verify-ipo-standalone:
	APP_DEPLOY_MODE=ipo_standalone bash scripts/run_browser_verification.sh

verify-ipo-standalone-record:
	APP_DEPLOY_MODE=ipo_standalone RECORD_VIDEO=1 bash scripts/run_browser_verification.sh

lint-app:
	ruff check app/

frontend-build:
	cd frontend && pnpm run build

frontend-test:
	cd frontend && pnpm test --run

.PHONY: guard-theme-tokens
guard-theme-tokens:
	cd frontend && node scripts/check_theme_tokens.mjs

quality: lint-app guard-permission guard-ghost guard-tenant guard-hygiene guard-theme-tokens test-guards frontend-build frontend-test
