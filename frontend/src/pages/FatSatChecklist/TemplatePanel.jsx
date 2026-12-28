import { StatusBadge } from "./helpers";

export default function TemplatePanel({
  canManage,
  busy,
  groups,
  templates,
  templateForm,
  setTemplateForm,
  onCreateTemplate,
}) {
  return (
    <section className="space-y-4">
      {canManage ? (
        <form
          onSubmit={onCreateTemplate}
          className="grid gap-3 md:grid-cols-2 border border-slate-200 rounded p-3"
        >
          <input
            className="border rounded px-2 py-1.5 text-sm"
            placeholder="模板编码"
            value={templateForm.template_code}
            onChange={(e) =>
              setTemplateForm((prev) => ({
                ...prev,
                template_code: e.target.value,
              }))
            }
            required
          />
          <input
            className="border rounded px-2 py-1.5 text-sm"
            placeholder="模板名称"
            value={templateForm.template_name}
            onChange={(e) =>
              setTemplateForm((prev) => ({
                ...prev,
                template_name: e.target.value,
              }))
            }
            required
          />
          <select
            className="border rounded px-2 py-1.5 text-sm"
            value={templateForm.checklist_type}
            onChange={(e) =>
              setTemplateForm((prev) => ({
                ...prev,
                checklist_type: e.target.value,
              }))
            }
          >
            <option value="FAT">FAT 出厂</option>
            <option value="SAT">SAT 现场</option>
          </select>
          <input
            className="border rounded px-2 py-1.5 text-sm"
            placeholder="设备类型"
            value={templateForm.equipment_type}
            onChange={(e) =>
              setTemplateForm((prev) => ({
                ...prev,
                equipment_type: e.target.value,
              }))
            }
            required
          />
          <input
            className="border rounded px-2 py-1.5 text-sm"
            placeholder="首项编码"
            value={templateForm.item_code}
            onChange={(e) =>
              setTemplateForm((prev) => ({
                ...prev,
                item_code: e.target.value,
              }))
            }
            required
          />
          <input
            className="border rounded px-2 py-1.5 text-sm"
            placeholder="首项名称"
            value={templateForm.item_name}
            onChange={(e) =>
              setTemplateForm((prev) => ({
                ...prev,
                item_name: e.target.value,
              }))
            }
            required
          />
          <select
            className="border rounded px-2 py-1.5 text-sm"
            value={templateForm.item_group}
            onChange={(e) =>
              setTemplateForm((prev) => ({
                ...prev,
                item_group: e.target.value,
              }))
            }
          >
            {(Array.isArray(groups) ? groups : []).map((group) => (
              <option key={group.code} value={group.code}>
                {group.name}
              </option>
            ))}
          </select>
          <label className="flex items-center gap-2 text-sm">
            <input
              type="checkbox"
              checked={templateForm.is_blocker}
              onChange={(e) =>
                setTemplateForm((prev) => ({
                  ...prev,
                  is_blocker: e.target.checked,
                }))
              }
            />
            强制阻塞项
          </label>
          <button
            type="submit"
            disabled={busy}
            className="md:col-span-2 rounded bg-slate-800 text-white px-3 py-2 text-sm"
          >
            创建模板并加入首项
          </button>
        </form>
      ) : null}

      <div className="overflow-x-auto border border-slate-200 rounded">
        <table className="min-w-full text-sm">
          <thead className="bg-slate-50 text-left">
            <tr>
              <th className="px-3 py-2">编码</th>
              <th className="px-3 py-2">名称</th>
              <th className="px-3 py-2">类型</th>
              <th className="px-3 py-2">设备类型</th>
              <th className="px-3 py-2">状态</th>
            </tr>
          </thead>
          <tbody>
            {templates.map((item) => (
              <tr key={item.id} className="border-t">
                <td className="px-3 py-2">{item.template_code}</td>
                <td className="px-3 py-2">{item.template_name}</td>
                <td className="px-3 py-2">{item.checklist_type}</td>
                <td className="px-3 py-2">{item.equipment_type}</td>
                <td className="px-3 py-2">
                  <StatusBadge value={item.is_active ? "启用" : "停用"} />
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </section>
  );
}
