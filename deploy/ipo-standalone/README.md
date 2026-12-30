# AI IPO 合规与尽调平台 — 独立外挂部署包

面向已有成熟 ERP/MES 的硬科技制造企业（半导体、机器人、汽车电子、智能硬件等），
以 **轻模式**（`APP_DEPLOY_MODE=ipo_standalone`）独立外挂部署本仓库中的 8 大 IPO 合规模块，
无需启用非标自动化 PMS 的售前 / 机加 / 装配 / 现场排程等业务流程。

| 组件 | 说明 |
|------|------|
| FastAPI 后端 | `APP_DEPLOY_MODE=ipo_standalone`，品牌默认「序川科技 · AI IPO 合规与尽调平台」 |
| Nginx | 前端静态资源 + API 反代 + SPA history fallback |
| PostgreSQL 16 | 主库 |
| Redis 7 | 缓存 |

## 1. 轻模式能力一览

1. ERP 数据接口与清洗（`/finance/erp-connector`）
2. 收入真实性核查（`/finance/revenue-compliance`）
3. 项目成本与毛利核查（`/finance/margin-waterfall`）
4. 存货账实核查（`/finance/inventory-compliance`）
5. 研发费用核查 / 飞书 RDM 对接（`/finance/timesheet-cost-rd-bridge`、`/integrations/feishu`）
6. AI 文档识别与证据关联（`/finance/ai-evidence`）
7. 凭证 ↔ 外部证据勾稽（`/finance/voucher-evidence`）
8. 四大循环一键底稿与迎检总控台（`/finance/ipo-workpaper-hub`）
9. 外部审计只读授权（`/system/external-audit-access`）+ 账号/组织最小系统入口

登录后默认进入 `/finance/ipo-workpaper-hub`，总控台顶部提供「3 步外挂接入引导」。

## 2. 前置条件

- Docker Engine 24+ / Docker Compose v2
- 能访问镜像仓库，或已导入离线镜像包

## 3. 一键启动

```bash
cd deploy/ipo-standalone
cp .env.example .env
# 编辑 .env：至少修改 POSTGRES_PASSWORD / REDIS_PASSWORD / SECRET_KEY
# 含空格的品牌名必须加引号（见 .env.example）
chmod +x scripts/*.sh
./scripts/deploy.sh
```

访问：`http://localhost:8080`（端口由 `HTTP_PORT` 控制）

### 3.1 首次库升级与管理员

```bash
./scripts/bootstrap_db.sh
# 默认管理员 admin / admin123（生产务必修改 ADMIN_PASSWORD）
```

`bootstrap_db.sh` 会：

1. 在容器内执行 `run_upgrade(..., strict=True)`，应用全部 `*_postgresql.sql`
2. 创建演示租户 `IPO_DEMO` 与超级管理员（带 `tenant_id`，IPO 读接口需要租户上下文）

### 3.2 一键验收

```bash
./scripts/smoke_test.sh
```

覆盖：`/api/runtime-config`、`/health`、首页、JWT 登录、8 大 IPO 读接口、
外部审计签发/吊销闭环、`healthcheck.sh` / `backup_db.sh`。

> 写接口（签发/吊销）需带 `Origin` 头以通过 CSRF；脚本已默认注入 `http://localhost:$HTTP_PORT`。

验证运行时配置：

```bash
curl -fsS http://127.0.0.1:8080/api/runtime-config | jq .
# 期望：deploy_mode=ipo_standalone，default_route=/finance/ipo-workpaper-hub
```

## 4. 启停与健康检查

```bash
./scripts/deploy.sh      # 构建前端 + 启动 + 健康检查
./scripts/healthcheck.sh # 仅健康检查
./scripts/stop.sh        # 停止全部服务
./scripts/smoke_test.sh  # 端到端冒烟
```

## 5. 关键环境变量

| 变量 | 默认 | 说明 |
|------|------|------|
| `APP_DEPLOY_MODE` | `ipo_standalone` | 后端部署模式；`full` 为完整 PMS |
| `APP_BRAND_NAME` | `序川科技 · AI IPO 合规与尽调平台` | 登录页 / 侧栏品牌名（**.env 中必须加引号**） |
| `VITE_DEPLOY_MODE` | `ipo_standalone` | 前端构建时静态兜底（后端不可达时仍走轻模式菜单） |
| `HTTP_PORT` | `8080` | 宿主机访问端口 |
| `UVICORN_WORKERS` | `1` | 后端 worker 数；内存充足可调 2/4 |
| `ENABLE_SCHEDULER` | `false` | 冷启动建议先关，稳定后再开 |
| `USE_HOST_NETWORK` | `0` | 设为 `1` 启用 host 网络覆盖（见下） |

> 完整 PMS 私有化部署请使用 `deploy/private/`（默认 `APP_DEPLOY_MODE=full`，行为 100% 兼容）。

### 5.1 网络模式说明

默认使用 Docker bridge 网络（`db` / `redis` / `backend` 服务名互通）。

在部分嵌套 Docker / Kubernetes 节点上，**bridge 跨容器连通会被策略阻断**。此时：

```bash
USE_HOST_NETWORK=1 ./scripts/deploy.sh
```

会叠加 `docker-compose.host.yml`：各服务使用 host 网络，经 `127.0.0.1` 互通，
Nginx 监听 `HTTP_PORT` 并反代本机 `8000`。

## 6. 备份与恢复

```bash
./scripts/backup_db.sh
./scripts/restore_db.sh ./backups/<backup>.sql.gz
```

## 7. 安全提示

- 生产环境务必更换 `SECRET_KEY` / 数据库与 Redis 密码 / 管理员密码
- 对中介开放只读令牌时使用「系统 → 外部审计只读授权」签发带水印访问
- 建议内网部署，必要时前置反向代理与 TLS
- 浏览器写请求会校验 CSRF（`Origin`/`Referer`）；自动化脚本请带 `Origin`

## 8. 常见问题

| 现象 | 原因 / 处理 |
|------|-------------|
| `source .env` 报 `·: command not found` | `APP_BRAND_NAME` 未加引号；参考 `.env.example` |
| 构建失败：`COPY uploads/ logs/ not found` | 已改为镜像内 `mkdir`；请使用当前仓库 `docker/Dockerfile` |
| backend 长期 unhealthy / worker 反复退出 | 默认改为 `UVICORN_WORKERS=1`，并拉长 health start_period |
| 容器互相连不上（db/redis timeout） | 设置 `USE_HOST_NETWORK=1` 后重新 `deploy.sh` |
| IPO 读接口 400「缺少租户」 | 先跑 `bootstrap_db.sh`，确保管理员绑定 `tenant_id` |
| 签发授权 403 CSRF | curl/脚本需加 `-H 'Origin: http://localhost:8080'` |
| `run_upgrade` 报 BLOB / permission_type | 已修复模型与 `*_postgresql.sql` 权限种子；请更新到本分支 |

## 9. 冷启动实测记录（2026-12-30）

| 项 | 结果 |
|----|------|
| 环境 | Cloud Agent VM；本机安装 Docker 29 + Compose v2，**真实容器**跑通 |
| 网络 | 该 VM bridge 跨容器不通 → `USE_HOST_NETWORK=1` |
| 镜像 | `postgres:16-alpine` / `redis:7-alpine` / `nginx:1.27-alpine` + 自建 backend |
| 迁移 | PostgreSQL 16 零基 `create_all` + 全部 `*_postgresql.sql`（`strict=True` 通过） |
| 冒烟 | `runtime-config` / `/health` / `/` / 登录 / 8 模块读接口 / 审计签发吊销 / 备份脚本 均通过 |
