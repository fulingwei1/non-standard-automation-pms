-- 补齐工时成本与研发归集（IPO 研发费用核查）依赖的 cost:manage 权限
-- SQLite / MySQL 已由 20260120_comprehensive_permissions 提供
INSERT INTO api_permissions (perm_code, perm_name, module, action, description, permission_type, is_active, is_system, created_at, updated_at)
SELECT 'cost:manage', '成本管理', 'cost', 'manage', '可以管理成本的完整生命周期', 'API', TRUE, TRUE, NOW(), NOW()
WHERE NOT EXISTS (SELECT 1 FROM api_permissions WHERE perm_code = 'cost:manage');

INSERT INTO role_api_permissions (role_id, permission_id)
SELECT r.id, p.id FROM roles r, api_permissions p
WHERE r.role_code IN ('ADMIN', 'CFO')
  AND p.perm_code = 'cost:manage'
  AND NOT EXISTS (
    SELECT 1 FROM role_api_permissions x WHERE x.role_id = r.id AND x.permission_id = p.id
  );
