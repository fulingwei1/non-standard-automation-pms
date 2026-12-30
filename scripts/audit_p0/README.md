# P0 动态复现验收套件（手工 / 本地）

原路径：`tests/audit_p0/`。已迁出自动 CI 收集目录，避免依赖 gitignore 的 `data/app.db`
以及约 60–150s 冷启动 uvicorn 拖红全量 pytest。

## 设计约定

- 断言「正确行为」；问题未修复前会 FAIL，修复后转 GREEN。
- **绝不碰真库**：运行在 `data/app.db` 的一次性沙箱副本上。
- CI 默认不收集本目录（不在 `tests/` 下）。

## 本地运行

```bash
# 需要本机存在 data/app.db
python -m pytest scripts/audit_p0 -m audit_p0 --timeout=180
```

若已有指向沙箱的后端：

```bash
AUDIT_P0_BASE_URL=http://127.0.0.1:8123 python -m pytest scripts/audit_p0 -m audit_p0
```
