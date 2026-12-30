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
chmod +x scripts/*.sh
./scripts/deploy.sh
```

访问：`http://localhost:8080`（端口由 `HTTP_PORT` 控制）

验证运行时配置：

```bash
curl -fsS http://127.0.0.1:8080/api/runtime-config | jq .
# 期望：deploy_mode=ipo_standalone，default_route=/finance/ipo-workpaper-hub
```

首次启动后建议执行库升级与管理员初始化（与完整 PMS 相同，复用仓库脚本）：

```bash
docker compose --env-file .env -f docker-compose.yml exec backend \
  python -c "from app.common.db_migration.upgrade import run_upgrade; from app.common.db_migration.engine_utils import get_upgrade_engine; e,u=get_upgrade_engine(); print(run_upgrade(e, database_url=u).to_dict())"
```

## 4. 启停与健康检查

```bash
./scripts/deploy.sh      # 构建前端 + 启动 + 健康检查
./scripts/healthcheck.sh # 仅健康检查
./scripts/stop.sh        # 停止全部服务
```

## 5. 关键环境变量

| 变量 | 默认 | 说明 |
|------|------|------|
| `APP_DEPLOY_MODE` | `ipo_standalone` | 后端部署模式；`full` 为完整 PMS |
| `APP_BRAND_NAME` | `序川科技 · AI IPO 合规与尽调平台` | 登录页 / 侧栏品牌名 |
| `VITE_DEPLOY_MODE` | `ipo_standalone` | 前端构建时静态兜底（后端不可达时仍走轻模式菜单） |
| `HTTP_PORT` | `8080` | 宿主机访问端口 |

> 完整 PMS 私有化部署请使用 `deploy/private/`（默认 `APP_DEPLOY_MODE=full`，行为 100% 兼容）。

## 6. 备份与恢复

```bash
./scripts/backup_db.sh
./scripts/restore_db.sh ./backups/<backup>.sql.gz
```

## 7. 安全提示

- 生产环境务必更换 `SECRET_KEY` / 数据库与 Redis 密码
- 对中介开放只读令牌时使用「系统 → 外部审计只读授权」签发带水印访问
- 建议内网部署，必要时前置反向代理与 TLS
