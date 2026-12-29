# 数据库迁移升级与生产基线初始化

本文说明如何在 **SQLite（开发默认）**、**MySQL 8.0（Docker 生产）**、**PostgreSQL（云部署）** 上完成：

1. 结构升级（建表 + 按序 SQL 迁移）
2. 模型-数据库一致性校验
3. 生产基线数据幂等初始化

> 盘点基线（`main`，含 PR #68–#110 后）：`migrations/` 顶层 SQL **417** 个（sqlite 213 / mysql 138 / postgresql 39 / 未标注 27）。  
> 默认一键升级纳入（跳过 seed/drop/cleanup 后）：sqlite **204** / mysql **136** / postgresql **39**。ORM 模型表约 **715** 张。  
> 历史 `alembic/versions` 与 `migrations/versions` 为遗留补丁；当前以 **ORM `create_all` + 方言 SQL + `schema_migrations` 账本** 为准。升级默认尽力执行 SQL（遗留脚本告警不阻断），收尾再 `create_all` 修复误删表；**缺表/缺列硬门禁**由 `verify_db_schema.py` 负责。

---

## 一键命令

在项目根目录执行（需已安装 `requirements-dev.txt` / 生产依赖，并配置 `SECRET_KEY` 或 `DEBUG=true`）：

### 1) 升级结构

```bash
# 使用当前环境 DATABASE_URL / SQLITE_DB_PATH
python scripts/db_upgrade.py

# 指定库
python scripts/db_upgrade.py --database-url 'sqlite:///./data/app.db'
python scripts/db_upgrade.py --database-url 'mysql+pymysql://user:pass@host:3306/pms'
python scripts/db_upgrade.py --database-url 'postgresql+psycopg2://user:pass@host:5432/pms'

# 预览将执行的迁移（不写库）
python scripts/db_upgrade.py --dry-run --json
```

行为要点：

- 先按 `Base.metadata.create_all(checkfirst=True)` 补齐缺失模型表
- 创建/使用 `schema_migrations` 账本，按文件名排序执行**未应用**的方言 SQL
- 默认跳过 `*seed*`、`*drop*` / `*cleanup*`；可用 `--include-seeds` / `--allow-destructive` 打开
- 语句级幂等：已存在表/列等冲突会被忽略；硬错误默认中止并返回非零码

### 2) 一致性校验

```bash
python scripts/verify_db_schema.py
python scripts/verify_db_schema.py --database-url 'sqlite:///./data/app.db' --json
```

- 比对 `Base.metadata.tables` 与实际表、关键列
- **缺表或缺列 → 退出码 1**，并打印清单
- `--check-extra` 时，多余业务表也视为失败（系统表 `schema_migrations` / `alembic_version` 默认忽略）

### 3) 生产基线初始化（幂等）

```bash
# 仅灌基线（假定结构已就绪）
python scripts/init_production_baseline.py

# 升级 + 初始化一条龙
python scripts/init_production_baseline.py --with-upgrade

# 生产建议显式设置管理员口令（仅新建账号时写入；已存在不覆盖）
ADMIN_USERNAME=admin ADMIN_PASSWORD='***' python scripts/init_production_baseline.py --with-upgrade
```

基线内容（重复执行安全）：

| 项 | 行为 |
|----|------|
| 默认租户 `DEFAULT` | 不存在则创建 |
| 9 大类岗位角色 | 不存在则创建；已存在**不覆盖**名称/权限范围，仅回填空的 `role_category` |
| API 权限 + `workbench:pm/engineer/executive` | 幂等 upsert；ADMIN 补齐全量权限映射 |
| SOD 互斥规则 | `seed_system_rules`，已存在跳过 |
| 统一审批流模板/节点/路由 | `init_approval_workflow_seeds`，已存在跳过 |
| 预置阶段模板 | 已存在跳过 |
| 费用分摊口径 | 当年无配置则写入 `STANDARD_SCIENTIFIC`（科学分摊）；已存在**不覆盖**（可在系统内切到 `SIMPLE_REVENUE`） |
| 管理员账号 | 不存在则创建；已存在**不改密码**（除非 `FORCE_ADMIN_PASSWORD=true`） |

---

## 推荐部署流程

### 新环境（空库）

```bash
export DEBUG=false
export SECRET_KEY='...'          # 生产必填
export DATABASE_URL='...'        # mysql / postgresql / sqlite

python scripts/db_upgrade.py
python scripts/verify_db_schema.py
python scripts/init_production_baseline.py
# 或: python scripts/init_production_baseline.py --with-upgrade
```

### 已有生产库升级

```bash
# 先备份
python scripts/db_upgrade.py
python scripts/verify_db_schema.py
python scripts/init_production_baseline.py   # 补齐缺失基线，不覆盖线上改动
```

### 本地开发重建（破坏性）

开发仍可使用 `python scripts/init_db.py`（会备份并删除本地 SQLite 后重建）。  
新环境/生产请优先使用上文三件套，避免误删数据。

---

## 方言与脚本筛选

| 方言 | 匹配文件 | 典型场景 |
|------|----------|----------|
| sqlite | `*sqlite*.sql` | 本地开发 |
| mysql | `*mysql*.sql` | Docker / 自建 MySQL 8.0 |
| postgresql | `*postgres*.sql` | 云托管 PostgreSQL |

不纳入默认升级：

- `migrations/skip/`
- `*.sql.disabled`
- 未标注方言的散落 SQL（可用内部 `include_unlabeled` 扩展，默认关闭）
- seed / destructive 文件（见上）

---

## 自动化验证

```bash
pytest tests/integration/test_db_zero_to_ready.py -v
```

该用例在临时干净 SQLite 上跑通：

`升级 → 一致性校验 → 基线初始化 → 重复幂等 → 应用导入冒烟`

---

## 相关入口

| 路径 | 说明 |
|------|------|
| `scripts/db_upgrade.py` | CLI 升级 |
| `scripts/verify_db_schema.py` | CLI 校验 |
| `scripts/init_production_baseline.py` | CLI 基线 |
| `app/common/db_migration/` | 共享实现 |
| `app/utils/init_permissions_data.py` | 权限与 workbench 种子 |
| `app/utils/init_approval_data.py` | 审批流种子 |
| `app/services/sod_access_review/seed.py` | SOD 规则种子 |
| `scripts/init_db.py` | 本地破坏性重建（开发） |
