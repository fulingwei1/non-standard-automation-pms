# 私有化部署交付包（`deploy/private/`）

面向内网/离线环境的开箱即用 Docker 私有化部署方案，包含：

| 组件 | 说明 |
|------|------|
| FastAPI 后端 | 复用仓库 `docker/Dockerfile` |
| Nginx | 前端静态资源 + API 反代 + SPA history fallback |
| PostgreSQL 16 | 主库（持久化卷） |
| Redis 7 | 缓存/队列（AOF + 密码） |

## 1. 前置条件

- Docker Engine 24+ / Docker Compose v2
- 能访问镜像仓库，或已导入离线镜像包
- 首次部署需构建前端 `frontend/dist`（`deploy.sh` 会自动执行）

## 2. 初始化

```bash
cd deploy/private
cp .env.private.example .env.private
# 编辑 .env.private：至少修改 POSTGRES_PASSWORD / REDIS_PASSWORD / SECRET_KEY
chmod +x scripts/*.sh
./scripts/deploy.sh
```

访问：`http://localhost:8080`（端口由 `HTTP_PORT` 控制）

首次启动后建议执行库升级与基线初始化（容器内）：

```bash
docker compose --env-file .env.private -f docker-compose.private.yml exec backend \
  python -c "from app.common.db_migration.upgrade import run_upgrade; from app.common.db_migration.engine_utils import get_upgrade_engine; e,u=get_upgrade_engine(); print(run_upgrade(e, database_url=u).to_dict())"
```

或使用仓库既有 `scripts/init_db.py` / 运维手册中的基线脚本创建管理员。

## 3. 健康检查

```bash
./scripts/healthcheck.sh
curl -fsS http://127.0.0.1:8080/healthz
curl -fsS http://127.0.0.1:8080/health
```

## 4. 升级

1. 拉取/导入新版本代码与镜像  
2. 备份数据库：`./scripts/backup_db.sh`  
3. 重新构建前端并滚动更新：

```bash
./scripts/deploy.sh
```

4. 执行迁移升级（同上 `run_upgrade`）  
5. 冒烟：登录、系统管理 → 外部审计访问授权、核心业务只读页

## 5. 备份与恢复

```bash
# 备份
./scripts/backup_db.sh
# 产物默认在 deploy/private/backups/*.sql.gz

# 恢复（会提示输入 YES）
./scripts/restore_db.sh ./backups/pms_pms_YYYYMMDD_HHMMSS.sql.gz
```

## 6. 内网离线镜像导入

在有网环境导出：

```bash
docker pull postgres:16-alpine
docker pull redis:7-alpine
docker pull nginx:1.27-alpine
# 再构建后端镜像后：
docker save postgres:16-alpine redis:7-alpine nginx:1.27-alpine pms-private-backend:latest \
  -o pms-private-images.tar
```

内网导入：

```bash
docker load -i pms-private-images.tar
# 将本仓库代码与 frontend/dist 同步到目标机后执行 deploy.sh
```

## 7. 安全建议

- `.env.private` 仅保留在部署主机，权限 `600`
- 生产环境通过反向代理终结 TLS，并限制管理端口只在内网可达
- 外部审计访客使用 `X-External-Audit-Token`，系统仅允许 portal 只读接口
- 定期执行 `backup_db.sh`，并异地存放备份文件

## 8. 文件清单

```
deploy/private/
├── docker-compose.private.yml
├── .env.private.example
├── nginx.conf
├── README.md
└── scripts/
    ├── deploy.sh
    ├── healthcheck.sh
    ├── backup_db.sh
    └── restore_db.sh
```
