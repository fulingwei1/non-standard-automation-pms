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
- 回归「登录 / 售前 / 标准模块库 / 财务与供应链看板 / IPO 合规模块」等核心路径
- 验证 `ipo_standalone` 独立外挂轻模式菜单收敛与重定向

## 一键命令

在仓库根目录：

```bash
# full 模式冒烟验收（临时 SQLite，不污染 data/app.db）
./scripts/run_browser_verification.sh

# 同时录屏（.webm）
RECORD_VIDEO=1 ./scripts/run_browser_verification.sh

# ipo_standalone 轻模式验收
APP_DEPLOY_MODE=ipo_standalone ./scripts/run_browser_verification.sh
APP_DEPLOY_MODE=ipo_standalone RECORD_VIDEO=1 ./scripts/run_browser_verification.sh
```

或通过 Makefile：

```bash
make verify-pms
make verify-pms-record
make verify-ipo-standalone
make verify-ipo-standalone-record
```

脚本会自动：

1. 在 `artifacts/verify-pms/`（或轻模式 `artifacts/verify-pms-ipo-standalone/`）下创建临时 SQLite 并 `scripts/init_db.py` 种入 `admin/admin123`
2. 将 `admin` 绑定到演示租户（优先 `LOCAL_DEMO`，否则 `DEFAULT`；平台超管默认无租户，租户看板冒烟需要公司上下文）
3. 以指定 `APP_DEPLOY_MODE`（默认 `full`）拉起后端 `uvicorn` 与 Vite 开发服（`/api` 代理到后端）
4. 预热 Vite 入口后运行对应 Playwright 套件
5. 退出时清理进程

## 覆盖路径（硬清单）

### full 模式（`verify-core-flows.spec.js`）

| # | 路径 | 说明 |
|---|------|------|
| 1 | `/login` → workstation/dashboard | 登录与主导航 |
| 2 | `/presales/workbench`、`/presales/lifecycle` | 售前工作台 / 方案与待询价（lifecycle） |
| 3 | `/presales/document-suite` | 售前五件套同源工作台 |
| 4 | `/engineering/module-library`、`/engineering/module-analytics` | 标准模块库与复用看板 |
| 5 | `/finance/cashflow-risk` | 现金流风险 |
| 6 | `/finance/margin-waterfall` | 单项目毛利瀑布穿透 |
| 7 | `/supply-chain/kit-readiness`、`/supply-chain/outsourcing-iqc` | 齐套就绪 / 外协 IQC |
| 8 | `/resources/capacity-load` | 产能负荷 |
| 9 | `/service/warranty-spare-parts` | 质保备件 |
| 10 | `/finance/erp-connector` | ERP 数据接口与清洗 |
| 11 | `/finance/revenue-compliance` | 收入确认合规 |
| 12 | `/finance/inventory-compliance` | 存货账实核查 |
| 13 | `/finance/voucher-evidence` | 凭证↔外部证据勾稽 |
| 14 | `/finance/ai-evidence` | AI 文档识别与证据关联 |
| 15 | `/finance/ipo-workpaper-hub` | 四大循环迎检总控台 |
| 16 | `/system/external-audit-access` | 外部审计只读授权（签发明文令牌 + 吊销闭环） |

合计：**登录 + 主导航 + 11 个原有业务页 + 6 个 IPO 页 + 外部审计交互 = full 冒烟硬清单**。

### ipo_standalone 轻模式（`verify-ipo-standalone.spec.js`）

| # | 断言 | 说明 |
|---|------|------|
| 1 | `GET /api/runtime-config` | `deploy_mode=ipo_standalone` + 轻模式品牌名 |
| 2 | 登录落地 | 自动进入 `/finance/ipo-workpaper-hub` 且展示「3 步外挂接入引导」 |
| 3 | 侧边栏收敛 | 隐藏售前/商机/机加等 PMS 专属菜单，仅 IPO + 最小系统入口 |
| 4 | 隐藏路径重定向 | 访问被隐藏路径友好回到迎检总控台 |

## 硬断言（任一项失败即不合）

全程监听并断言：

- **0** 未捕获 `pageerror`
- **0** React ErrorBoundary / 白屏（文案「页面出了点问题」等）
- **0** 意外 API **5xx** 或 **422** 响应（仅统计 `/api/`）

## 留证产物（无证不合）

| 模式 | 目录 |
|------|------|
| full | `artifacts/verify-pms/` |
| ipo_standalone | `artifacts/verify-pms-ipo-standalone/` |

（已 gitignore，勿提交二进制）

| 产物 | 路径 |
|------|------|
| 关键页截图 | `artifacts/.../screenshots/*.png` |
| 录屏（需 `RECORD_VIDEO=1`） | `artifacts/.../videos/*.webm` 与 `test-results/**/*.webm` |
| 验收报告 | `artifacts/.../reports/acceptance-report.json` |
| Playwright JSON/HTML | `artifacts/.../reports/` |

### 「无证不合」判定标准

合并评审视为**证据不足 / 不可合入**，若同时满足：

1. 未附上本次运行的 `acceptance-report.json`（或 PR 描述中的等价通过清单），**或**
2. 缺少核心页截图（至少 login + main-nav / hub + 各看板各 1 张），**或**
3. 硬断言未全绿（pageerror / ErrorBoundary / 5xx|422 任一非零）

推荐：对高风险 UI 变更额外附 `RECORD_VIDEO=1` 的 `.webm`。

## 相关文件

- Skill：`.cursor/skills/verify-pms/SKILL.md`（本文件）
- 编排脚本：`scripts/run_browser_verification.sh`
- Playwright 配置：`frontend/playwright.verify.config.js`
- 用例：`frontend/e2e/verify-core-flows.spec.js`、`frontend/e2e/verify-ipo-standalone.spec.js`
- 硬守卫 helper：`frontend/e2e/helpers/verify-guards.js`

## 静态踩坑护栏（同 PR 工程底座）

```bash
make guard-hygiene          # 单号反模式 + extra=forbid 单测棘轮
make guard-tenant           # 租户隔离遗漏棘轮
make guard-all              # 全部 ci_guard_*.py
pytest tests/unit/test_ci_guard_*.py -q
```

## 故障排查

- 后端起不来：看 `artifacts/verify-pms*/backend.log`
- 前端起不来：看 `artifacts/verify-pms*/frontend.log`；确认 `pnpm install` 与端口空闲
- Chromium 缺失：`cd frontend && pnpm exec playwright install chromium`
- 登录失败：确认 init_db 使用的是本脚本的临时库，默认 `admin` / `admin123`
- 轻模式未生效：确认后端日志与 `/api/runtime-config` 的 `deploy_mode` 为 `ipo_standalone`
