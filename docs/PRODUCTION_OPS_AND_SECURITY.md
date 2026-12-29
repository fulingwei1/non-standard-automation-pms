# 生产上线与安全运维手册

本文覆盖：上线前体检、每日定时备份、月度恢复演练、审计归档验真。

相关脚本：

| 脚本 | 作用 |
|------|------|
| `scripts/prod_preflight_check.py` | 生产启动安全自检 |
| `scripts/db_backup.py` | 多方言备份 + 轮转 |
| `scripts/db_restore_verify.py` | 隔离恢复演练 + schema 校验 |
| `scripts/archive_audit_logs.py` | 审计日志防篡改归档 / 验真 |
| `scripts/db_upgrade.py` | 幂等升级 |
| `scripts/verify_db_schema.py` | 结构一致性 |
| `scripts/init_production_baseline.py` | 生产基线（可 `--force-password-change`） |

共享实现：`app/common/ops/`。

---

## 1. 上线前体检（必做）

```bash
# 严格模式：存在 CRITICAL 则非零退出（可接 Docker entrypoint / CI）
python scripts/prod_preflight_check.py --strict

# 仅看报告（开发态）
DEBUG=true python scripts/prod_preflight_check.py

# JSON 输出
python scripts/prod_preflight_check.py --strict --json
```

检查项：

- `SECRET_KEY` / `JWT_SECRET` 强度与弱值拦截
- `DEBUG=False`
- `CORS_ORIGINS` 通配符拦截
- HTTPS / Secure Cookie 配置提示
- 数据库连通 + `verify_db_schema`（0 缺表 0 缺列）
- 默认管理员弱口令检测
- 关键目录权限抽查

修复指引会出现在每条 CRITICAL/WARNING 的 `fix` 字段。

### 默认管理员强制改密

```bash
# 初始化并标记首次登录强制改密
python scripts/init_production_baseline.py --with-upgrade --force-password-change

# 或环境变量
FORCE_PASSWORD_CHANGE=1 python scripts/init_production_baseline.py
```

登录响应与 `/auth/me` 均含 `must_change_password`；前端会引导至 `/settings?section=security`。改密成功后标记清除。

---

## 2. 每日定时备份

```bash
# 手动一次
python scripts/db_backup.py --backup-dir /var/backups/pms --retain-days 7 --retain-count 14

# 指定库
DATABASE_URL='sqlite:////var/lib/pms/app.db' python scripts/db_backup.py
```

产出：

```
/var/backups/pms/pms_<dialect>_YYYYMMDD_HHMMSS/
  database.sqlite.gz   # 或 dump.sql.gz
  manifest.json        # SHA-256、方言、表数、行数抽样、schema 版本
/var/backups/pms/pms_<dialect>_YYYYMMDD_HHMMSS.tar.gz
```

### cron 示例

```cron
# /etc/cron.d/pms-db-backup
SHELL=/bin/bash
PATH=/usr/local/bin:/usr/bin:/bin
0 2 * * * pms cd /opt/pms && /opt/pms/.venv/bin/python scripts/db_backup.py --backup-dir /var/backups/pms >> /var/log/pms/backup.log 2>&1
```

### systemd timer 示例

参见 `scripts/ops_systemd/`：

```bash
sudo cp scripts/ops_systemd/pms-db-backup.service /etc/systemd/system/
sudo cp scripts/ops_systemd/pms-db-backup.timer /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now pms-db-backup.timer
```

---

## 3. 月度恢复演练

```bash
# 选最近一份备份目录
BACKUP=$(ls -dt /var/backups/pms/pms_* | head -1)

# 默认恢复到隔离临时 SQLite，绝不覆盖线上库
python scripts/db_restore_verify.py --backup-dir "$BACKUP"

# 显式目标（危险）：必须双确认
python scripts/db_restore_verify.py \
  --backup-dir "$BACKUP" \
  --target 'sqlite:////tmp/pms_restore_drill.db' \
  --i-understand-overwrite
```

成功输出 `PASS`：完整性校验通过 + `verify_schema` 0 缺表 0 缺列。

建议每月 cron：

```cron
0 4 1 * * pms cd /opt/pms && /opt/pms/.venv/bin/python scripts/db_restore_verify.py --backup-dir $(ls -dt /var/backups/pms/pms_* | head -1) >> /var/log/pms/restore_drill.log 2>&1
```

---

## 4. 审计归档与验真

默认只读归档，不删除线上数据。

```bash
# 按月归档 permission_audits + login_attempts
python scripts/archive_audit_logs.py --month 2026-03 --output-dir /var/backups/pms/audit

# 指定区间
python scripts/archive_audit_logs.py --start 2026-03-01 --end 2026-03-31

# 独立验真（单字节篡改 → TAMPERED）
python scripts/archive_audit_logs.py --verify /var/backups/pms/audit/audit_2026-03_...

# 归档后 purge（危险，需双确认）
python scripts/archive_audit_logs.py --month 2026-03 --purge-archived --confirm
```

归档包：

```
audit_<label>_<stamp>/
  audit_records.jsonl.gz   # 逐条 chain_hash
  archive_manifest.json    # tip_hash / payload SHA-256
```

---

## 5. Docker 启动前钩子示例

```dockerfile
# entrypoint 片段
python scripts/prod_preflight_check.py --strict || exit 1
exec uvicorn app.main:app --host 0.0.0.0 --port 8000
```

---

## 6. 验收命令速查

```bash
# 集成测试
pytest tests/integration/test_ops_backup_and_security.py tests/integration/test_db_zero_to_ready.py -q

# 手动冒烟（干净 SQLite）
export DEBUG=true ENABLE_SCHEDULER=false
python scripts/db_upgrade.py --database-url sqlite:////tmp/pms_ops.db
python scripts/init_production_baseline.py --database-url sqlite:////tmp/pms_ops.db --force-password-change
python scripts/db_backup.py --database-url sqlite:////tmp/pms_ops.db --backup-dir /tmp/pms_backups
python scripts/db_restore_verify.py --backup-dir "$(ls -dt /tmp/pms_backups/pms_* | head -1)"
python scripts/prod_preflight_check.py --database-url sqlite:////tmp/pms_ops.db
```
