---
name: verify-pms
description: >-
  非标自动化 PMS 真浏览器端到端验收（支持录屏留证）与「无证不合」判定。
  在合并前需要冒烟验收、录屏/截图证据、或排查页面崩溃/5xx/422 时使用本 Skill。
---

# verify-pms — 真浏览器验收 + 录屏留证

## 何时使用

- 功能 PR 合并前做**真浏览器**冒烟（不是仅 API/单元测试）
- 需要 `.webm` 录屏 + 关键页截图作为评审证据
- 回归「登录 / 售前 / 标准模块库 / 财务与供应链看板」等核心路径

## 一键命令

在仓库根目录：

```bash
# 冒烟验收（临时 SQLite，不污染 data/app.db）
./scripts/run_browser_verification.sh

# 同时录屏（.webm）
RECORD_VIDEO=1 ./scripts/run_browser_verification.sh
```

或通过 Makefile：

```bash
make verify-pms
make verify-pms-record
```

脚本会自动：

1. 在 `artifacts/verify-pms/` 下创建临时 SQLite 并 `scripts/init_db.py` 种入 `admin/admin123`
2. 将 `admin` 绑定到演示租户（优先 `LOCAL_DEMO`，否则 `DEFAULT`；平台超管默认无租户，租户看板冒烟需要公司上下文）
3. 拉起后端 `uvicorn`（默认 `:8002`）与 Vite 开发服（默认 `:5173`，`/api` 代理到后端）
4. 预热 Vite 入口后运行 Playwright 套件 `frontend/e2e/verify-core-flows.spec.js`
5. 退出时清理进程

## 覆盖路径（硬清单）

| # | 路径 | 说明 |
|---|------|------|
| 1 | `/login` → workstation/dashboard | 登录与主导航 |
| 2 | `/presales/workbench`、`/presales/lifecycle` | 售前工作台 / 方案与待询价（lifecycle） |
| 3 | `/presales/document-suite` | 售前五件套同源工作台（需求→技术方案→报价→技术协议→商务合同） |
| 4 | `/engineering/module-library`、`/engineering/module-analytics` | 标准模块库与复用看板 |
| 5 | `/finance/cashflow-risk` | 现金流风险 |
| 6 | `/finance/margin-waterfall` | 单项目毛利瀑布穿透 + 双口径三费对比 + 终验复盘 |
| 7 | `/supply-chain/kit-readiness`、`/supply-chain/outsourcing-iqc` | 齐套就绪 / 外协 IQC |
| 8 | `/resources/capacity-load` | 产能负荷 |
| 9 | `/service/warranty-spare-parts` | 质保备件 |

合计：**登录 + 主导航 + 11 个业务页 = 13 项路径**（硬断言全程生效）。

## 硬断言（任一项失败即不合）

全程监听并断言：

- **0** 未捕获 `pageerror`
- **0** React ErrorBoundary / 白屏（文案「页面出了点问题」等）
- **0** 意外 API **5xx** 或 **422** 响应（仅统计 `/api/`）

## 留证产物（无证不合）

目录：`artifacts/verify-pms/`（已 gitignore，勿提交二进制）

| 产物 | 路径 |
|------|------|
| 关键页截图 | `artifacts/verify-pms/screenshots/*.png` |
| 录屏（需 `RECORD_VIDEO=1`） | `artifacts/verify-pms/videos/*.webm` 与 `test-results/**/*.webm` |
| 验收报告 | `artifacts/verify-pms/reports/acceptance-report.json` |
| Playwright JSON/HTML | `artifacts/verify-pms/reports/` |

### 「无证不合」判定标准

合并评审视为**证据不足 / 不可合入**，若同时满足：

1. 未附上本次运行的 `acceptance-report.json`（或 PR 描述中的等价通过清单），**或**
2. 缺少核心页截图（至少 login + main-nav + 各看板各 1 张），**或**
3. 硬断言未全绿（pageerror / ErrorBoundary / 5xx|422 任一非零）

推荐：对高风险 UI 变更额外附 `RECORD_VIDEO=1` 的 `.webm`。

## 相关文件

- Skill：`.cursor/skills/verify-pms/SKILL.md`（本文件）
- 编排脚本：`scripts/run_browser_verification.sh`
- Playwright 配置：`frontend/playwright.verify.config.js`
- 用例：`frontend/e2e/verify-core-flows.spec.js`
- 硬守卫 helper：`frontend/e2e/helpers/verify-guards.js`

## 静态踩坑护栏（同 PR 工程底座）

```bash
make guard-hygiene          # 单号反模式 + extra=forbid 单测棘轮
make guard-tenant           # 租户隔离遗漏棘轮
make guard-all              # 全部 ci_guard_*.py
pytest tests/unit/test_ci_guard_*.py -q
```

## 故障排查

- 后端起不来：看 `artifacts/verify-pms/backend.log`
- 前端起不来：看 `artifacts/verify-pms/frontend.log`；确认 `pnpm install` 与端口 5173 空闲
- Chromium 缺失：`cd frontend && pnpm exec playwright install chromium`
- 登录失败：确认 init_db 使用的是本脚本的临时库，默认 `admin` / `admin123`
