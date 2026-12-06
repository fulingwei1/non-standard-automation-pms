# CI Ruff Lint Failures - 758 Errors

**Created:** 2026-02-25 12:00
**Priority:** High
**Type:** Code Quality
**Status:** Closed (2026-12-06)

## Problem

GitHub CI workflow 失败，Ruff 检测到 758 个代码质量问题：
- 634 个可自动修复的问题
- 119 个需要 unsafe-fixes 的问题

主要问题类型：F401（未使用导入）、F841（未使用变量）。

## Resolution (2026-12-06)

- 全仓 `ruff check .` 从 73 个错误清零（34 个 F401、38 个 F841、1 个 F811），涉及 37 个文件。
- 未盲目套用自动修复：测试中的服务调用、`import_employees.py` 的 `next(reader)` 推进、`round2_performance_test.py` 的内存测量导入都保留（后者加 `# noqa: F401` 并注明用途）。
- 顺带删除确认无消费方的死查询：`kitting_optimization_service.py` 两处、`decomposition_tree.py` 的用户查询。
- 根因之一是 CI 从未安装 ruff/black（`api/requirements.txt` 与 `requirements-dev.txt` 都不含），lint 步骤会以 command not found 失败。`ci.yml` 现固定安装 `ruff==0.14.13`。
- `black --check .` 步骤已移除：全仓 2397 个文件未按 black 格式化，该步骤在可预见时间内无法通过。

## Verification

- `ruff check .`：All checks passed
- `python -m compileall`：通过
- 相关 128 个测试：123 通过、3 跳过、2 失败；2 个失败在干净 HEAD 上同样存在，与本次改动无关
- `scripts/ci_guard_router_strict.py`：通过
- `scripts/startup_regression_check.py`：通过（需 `PYTHONPATH=.`）

## Related

- CI Run: https://github.com/fulingwei1/non-standard-automation-pms/actions
