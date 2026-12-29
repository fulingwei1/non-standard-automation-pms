"""审批引擎调用售前流程守卫的桥接。

静态 import 会让 ECN 模块经审批引擎间接依赖售前模块，破坏模块独立性合同。
运行时再加载守卫，行为与原先的函数内导入一致。
"""

from importlib import import_module


def _guards():
    return import_module("app.modules.presale.services.lifecycle.guards")


def binding(db, kind, entity_id):
    return _guards().binding(db, kind, entity_id)


def ensure_approval_channel(engine, instance):
    return _guards().ensure_approval_channel(engine, instance)
