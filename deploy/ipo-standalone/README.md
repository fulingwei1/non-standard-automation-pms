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
- 宿主机需有 `pnpm`（或 `npm`）用于构建前端，`curl` 用于健康检查，`python3` 用于验收脚本
- 后端冷启动导入路由通常需要 1~3 分钟，建议预留 4 GB 以上内存

## 3. 一键启动

```bash
cd deploy/ipo-standalone
cp .env.example .env
# 编辑 .env：修改 POSTGRES_PASSWORD / REDIS_PASSWORD / SECRET_KEY，并按实际访问地址设置 CORS_ORIGINS
chmod +x scripts/*.sh
./scripts/deploy.sh
ADMIN_PASSWORD='<至少 8 位的强密码>' ./scripts/bootstrap_db.sh
```

`deploy.sh` 依次构建前端和后端镜像、启动 PostgreSQL 与 Redis、执行数据库迁移，最后启动后端和 Nginx。
先迁移再启动后端，后端启动时的基础数据初始化才能找到所需的表。

`bootstrap_db.sh` 可重复执行，依次完成：

1. 按 ORM 模型建表，写入基线角色，使迁移脚本中的角色授权在空库上生效
2. 以严格模式执行全部 `*_postgresql.sql`，任一语句失败即中止
3. 校验模型与实际表结构一致
4. 初始化基线权限、审批流和管理员，并把管理员绑定到默认租户（IPO 接口要求租户上下文）

管理员已存在时不会改动密码。可用 `ADMIN_USER`、`TENANT_CODE` 指定账号和租户编码。

访问：`http://localhost:8080`（端口由 `HTTP_PORT` 控制）

验证运行时配置：

```bash
curl -fsS http://127.0.0.1:8080/api/runtime-config
# 期望：deploy_mode=ipo_standalone，default_route=/finance/ipo-workpaper-hub
```

## 4. 启停与健康检查

```bash
./scripts/deploy.sh      # 构建 + 迁移 + 启动 + 健康检查（升级版本时同样执行）
./scripts/healthcheck.sh # 仅健康检查，要求后端依赖全部正常
./scripts/stop.sh        # 停止全部服务，保留数据卷
```

## 5. 关键环境变量

| 变量 | 默认 | 说明 |
|------|------|------|
| `APP_DEPLOY_MODE` | `ipo_standalone` | 后端部署模式；`full` 为完整 PMS |
| `APP_BRAND_NAME` | `序川科技 · AI IPO 合规与尽调平台` | 登录页 / 侧栏品牌名 |
| `VITE_DEPLOY_MODE` | `ipo_standalone` | 前端构建时静态兜底（后端不可达时仍走轻模式菜单） |
| `HTTP_PORT` | `8080` | 宿主机访问端口 |
| `CORS_ORIGINS` | `["http://localhost:8080"]` | 允许发起写操作的访问地址，须包含实际使用的协议、主机和端口 |
| `ENABLE_SCHEDULER` | `true` | 是否启用后台定时任务 |

`.env` 按 `KEY=VALUE` 逐行读取，值中可以包含空格，不支持 `${VAR}` 引用。
调用脚本时显式传入的同名环境变量优先于 `.env`。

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

## 8. 发版前验收

```bash
ADMIN_PASSWORD='<管理员密码>' ./scripts/smoke_test.sh           # 验收已运行的服务
ADMIN_PASSWORD='<管理员密码>' ./scripts/smoke_test.sh --deploy  # 先部署、初始化，再验收
```

脚本检查 `/health` 及数据库、Redis 依赖，`/api/runtime-config` 的模式与品牌名，首页与 SPA 回退，
登录与权限接口，8 大 IPO 模块读接口，外部审计授权的签发、访问、吊销及吊销后拒绝访问，
以及 `healthcheck.sh` 和 `backup_db.sh`。任一项失败时退出码为 1。

- 每次执行会留下一条已吊销的外部审计授权记录；验收产生的备份在结束后删除，`SKIP_BACKUP=1` 可跳过备份检查
- `BASE_URL` 可指定访问地址；`ORIGIN` 默认取 `CORS_ORIGINS` 的第一项
- 登录接口限流为每分钟 5 次，连续复验时请间隔执行
- 要验证全新空库，请在独立的测试机上执行 `--deploy`

## 9. 常见问题

| 现象 | 原因与处理 |
|------|-----------|
| 写操作返回 403「CSRF验证失败」 | 把浏览器地址栏中的 `协议://主机:端口` 加入 `CORS_ORIGINS` 后重新执行 `deploy.sh`；用脚本调用时带上 `Origin` 头 |
| 接口返回 400「当前用户缺少租户上下文」 | 执行 `bootstrap_db.sh` 为管理员绑定租户 |
| 财务人员看不到「研发费用核查」 | 该模块需要 `cost:manage` 权限，默认只授予 `ADMIN` 和 `CFO`，可在账号权限中心分配 |
| 后端长时间未就绪，日志反复出现 `Child process ... died` | 当前 uvicorn 版本的多 worker 模式会杀掉启动超过 5 秒的子进程，请保留编排中的单 worker 配置 |
| 后端日志出现连接 `db:5432` 超时 | Docker 网桥转发被宿主机防火墙拦截，检查 `iptables` / `iptables-legacy` 的 `FORWARD` 链是否为 `DROP` |
| 数据库连接串解析失败 | `POSTGRES_PASSWORD`、`REDIS_PASSWORD` 含 `@`、`/` 等特殊字符，改用字母和数字 |
| 迁移失败导致 `deploy.sh` 中止 | 按输出的文件名和错误修正迁移脚本后重跑，已成功的迁移会自动跳过 |

## 10. 冷启动实测记录（2026-12-30）

| 项 | 结果 |
|----|------|
| 环境 | Linux 4 核 16 GB，Docker 29.1 + Compose v2.40，默认 bridge 网络 |
| 容器 | `postgres:16-alpine`、`redis:7-alpine`、`nginx:1.27-alpine`、本地构建的后端镜像，全部真实运行 |
| 迁移 | 空库新建 809 张表，70 个 `*_postgresql.sql` 严格模式全部通过，模型与表结构一致；重复执行全部跳过 |
| 验收脚本 | `smoke_test.sh` 33 项全部通过 |
| 运维脚本 | `healthcheck.sh`、`backup_db.sh`、`restore_db.sh`、`stop.sh` 及停止后重新启动均正常 |
| 浏览器 | 登录后进入迎检总控台，13 个轻模式页面均可打开，无页面异常和接口报错 |
