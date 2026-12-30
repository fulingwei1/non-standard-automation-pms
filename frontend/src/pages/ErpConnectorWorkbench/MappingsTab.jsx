import {
  Button,
  Card,
  CardContent,
  CardHeader,
  CardTitle,
  Input,
} from "../../components/ui";
import { SimpleTable } from "./shared";

export default function MappingsTab({
  canWrite,
  busy,
  mappings,
  unmapped,
  mappingForm,
  setMappingForm,
  mappingFilter,
  setMappingFilter,
  mappingTypes,
  onReload,
  onUpsertMapping,
  onDeleteMapping,
}) {
  return (
    <div className="space-y-4">
      {unmapped && unmapped.total_unmapped > 0 && (
        <Card hover={false}>
          <CardContent className="py-4 text-amber-300 text-sm">
            未映射项提示：共 {unmapped.total_unmapped} 条
            {Object.entries(unmapped.by_type || {})
              .filter(([, n]) => n > 0)
              .map(([k, n]) => ` · ${k}=${n}`)
              .join("")}
          </CardContent>
        </Card>
      )}

      <Card hover={false}>
        <CardHeader>
          <CardTitle className="text-base">筛选</CardTitle>
        </CardHeader>
        <CardContent className="flex flex-wrap gap-3 items-center">
          <select
            className="rounded border border-white/10 bg-transparent px-3 py-2 text-sm"
            value={mappingFilter.mapping_type}
            onChange={(e) =>
              setMappingFilter({ ...mappingFilter, mapping_type: e.target.value })
            }
          >
            <option value="">全部类型</option>
            {mappingTypes.map(([k, v]) => (
              <option key={k} value={k}>{v}</option>
            ))}
          </select>
          <Input
            placeholder="关键词"
            value={mappingFilter.keyword}
            onChange={(e) =>
              setMappingFilter({ ...mappingFilter, keyword: e.target.value })
            }
          />
          <label className="text-sm text-slate-300 flex items-center gap-2">
            <input
              type="checkbox"
              checked={mappingFilter.unmapped_only}
              onChange={(e) =>
                setMappingFilter({
                  ...mappingFilter,
                  unmapped_only: e.target.checked,
                })
              }
            />
            仅未映射
          </label>
          <Button onClick={onReload}>查询</Button>
        </CardContent>
      </Card>

      {canWrite && (
        <Card hover={false}>
          <CardHeader>
            <CardTitle className="text-base">新增 / 更新映射</CardTitle>
          </CardHeader>
          <CardContent className="grid gap-3 md:grid-cols-3">
            <select
              className="rounded border border-white/10 bg-transparent px-3 py-2 text-sm"
              value={mappingForm.mapping_type}
              onChange={(e) =>
                setMappingForm({ ...mappingForm, mapping_type: e.target.value })
              }
            >
              {mappingTypes.map(([k, v]) => (
                <option key={k} value={k}>{v}</option>
              ))}
            </select>
            <Input
              placeholder="ERP 编码"
              value={mappingForm.erp_code}
              onChange={(e) =>
                setMappingForm({ ...mappingForm, erp_code: e.target.value })
              }
            />
            <Input
              placeholder="PMS 编码"
              value={mappingForm.pms_code}
              onChange={(e) =>
                setMappingForm({ ...mappingForm, pms_code: e.target.value })
              }
            />
            <Input
              placeholder="ERP 名称"
              value={mappingForm.erp_name}
              onChange={(e) =>
                setMappingForm({ ...mappingForm, erp_name: e.target.value })
              }
            />
            <Input
              placeholder="PMS 名称"
              value={mappingForm.pms_name}
              onChange={(e) =>
                setMappingForm({ ...mappingForm, pms_name: e.target.value })
              }
            />
            <Button onClick={onUpsertMapping} disabled={busy}>
              保存映射
            </Button>
          </CardContent>
        </Card>
      )}

      <Card hover={false}>
        <CardHeader>
          <CardTitle className="text-base">映射表</CardTitle>
        </CardHeader>
        <CardContent>
          <SimpleTable
            columns={[
              { key: "mapping_type", label: "类型" },
              { key: "erp_code", label: "ERP 编码" },
              { key: "pms_code", label: "PMS 编码" },
              { key: "erp_name", label: "ERP 名称" },
              { key: "pms_name", label: "PMS 名称" },
              {
                key: "is_unmapped",
                label: "状态",
                render: (r) => (r.is_unmapped ? "未映射" : "已映射"),
              },
              {
                key: "actions",
                label: "操作",
                render: (r) =>
                  canWrite ? (
                    <Button size="sm" onClick={() => onDeleteMapping(r.id)}>
                      删除
                    </Button>
                  ) : null,
              },
            ]}
            rows={mappings}
            empty="暂无映射"
          />
        </CardContent>
      </Card>
    </div>
  );
}
