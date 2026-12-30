import { useCallback, useState } from "react";
import { Badge, Button, FormField, toast } from "../../components/ui";
import { erpConnectorApi } from "../../services/api/erpConnector";
import { EMPTY_MAPPING, PAGE_SIZE, fillForm, payload } from "./helpers";
import { CheckField, DataTable, Notice, OptionSelect, Pager, Section } from "./shared";
import { useAction, useRemote } from "./useRemote";

const VIEWS = { all: "全部映射", active: "已启用", inactive: "已停用", unmapped: "未映射项" };

function MappingForm({ initial, types, busy, onSubmit, onCancel }) {
  const [form, setForm] = useState(() => fillForm(EMPTY_MAPPING, initial));
  const locked = Boolean(initial.id || initial.locked);
  const bind = (key) => ({
    name: `mapping-${key}`,
    value: form[key],
    onChange: (e) => setForm({ ...form, [key]: e.target.value }),
  });
  return (
    <Section title={initial.id ? "编辑映射" : "新增映射"}>
      <form
        className="space-y-4"
        onSubmit={(e) => {
          e.preventDefault();
          onSubmit(form, initial.id);
        }}
      >
        <div className="grid gap-4 md:grid-cols-3">
          <OptionSelect label="映射类型" options={types} disabled={locked} {...bind("mapping_type")} />
          <FormField label="ERP 编码" required disabled={locked} {...bind("erp_code")} />
          <FormField label="ERP 名称" {...bind("erp_name")} />
          <FormField label="PMS 编码" required {...bind("pms_code")} />
          <FormField label="PMS 名称" placeholder="留空时自动匹配已有主数据" {...bind("pms_name")} />
          <FormField label="备注" {...bind("remark")} />
        </div>
        <CheckField
          id="mapping-active"
          label="启用该映射"
          checked={form.is_active}
          onChange={(v) => setForm({ ...form, is_active: v })}
        />
        <div className="flex gap-2">
          <Button type="submit" disabled={busy}>保存映射</Button>
          <Button type="button" variant="ghost" onClick={onCancel}>取消</Button>
        </div>
      </form>
    </Section>
  );
}

function UnmappedSummary({ summary, types, onPick }) {
  if (!summary.total_unmapped) return <Notice variant="success">当前没有未映射项</Notice>;
  return (
    <Notice variant="warning">
      <p>共 {summary.total_unmapped} 项未映射，其中 {summary.blocking_count} 项会拦截数据入库。</p>
      <div className="mt-2 flex flex-wrap gap-2">
        {Object.entries(summary.by_type || {})
          .filter(([, n]) => n > 0)
          .map(([type, n]) => (
            <Button key={type} size="sm" variant="outline" onClick={() => onPick(type)}>
              {types[type]} {n}
            </Button>
          ))}
      </div>
    </Notice>
  );
}

function mappingColumns(types, canWrite, actions) {
  const columns = [
    { key: "mapping_type", label: "类型", render: (r) => types[r.mapping_type] },
    { key: "erp_code", label: "ERP 编码" },
    { key: "erp_name", label: "ERP 名称" },
    { key: "pms_code", label: "PMS 编码" },
    { key: "pms_name", label: "PMS 名称" },
    {
      key: "is_active",
      label: "状态",
      render: (r) => <Badge variant={r.is_active ? "success" : "secondary"}>{r.is_active ? "启用" : "停用"}</Badge>,
    },
    { key: "remark", label: "备注", render: (r) => <span className="whitespace-normal">{r.remark || "-"}</span> },
  ];
  if (canWrite) {
    columns.push({
      key: "actions",
      label: "操作",
      render: (r) => (
        <div className="flex gap-1">
          <Button size="sm" variant="ghost" onClick={() => actions.edit(r)}>编辑</Button>
          <Button size="sm" variant="ghost" disabled={actions.busy} onClick={() => actions.toggle(r)}>
            {r.is_active ? "停用" : "启用"}
          </Button>
          <Button size="sm" variant="ghost" disabled={actions.busy} onClick={() => actions.remove(r)}>删除</Button>
        </div>
      ),
    });
  }
  return columns;
}

function unmappedColumns(types, canWrite, edit) {
  const columns = [
    { key: "mapping_type", label: "类型", render: (r) => types[r.mapping_type] },
    { key: "erp_code", label: "ERP 编码" },
    { key: "erp_name", label: "ERP 名称" },
    { key: "occurrences", label: "出现次数" },
    {
      key: "blocking",
      label: "影响",
      render: (r) => <Badge variant={r.blocking ? "danger" : "warning"}>{r.blocking ? "拦截入库" : "仅提示"}</Badge>,
    },
    { key: "suggested_pms_code", label: "建议 PMS 编码" },
  ];
  if (canWrite) {
    columns.push({
      key: "actions",
      label: "操作",
      render: (r) => (
        <Button
          size="sm"
          variant="outline"
          onClick={() =>
            edit({ ...r, locked: true, pms_code: r.suggested_pms_code, pms_name: r.suggested_pms_name })
          }
        >
          配置映射
        </Button>
      ),
    });
  }
  return columns;
}

function listParams({ mapping_type, view, keyword }, page) {
  return {
    page,
    page_size: PAGE_SIZE,
    mapping_type: mapping_type || undefined,
    keyword: keyword || undefined,
    unmapped_only: view === "unmapped" || undefined,
    is_active: view === "active" ? true : view === "inactive" ? false : undefined,
  };
}

function MappingFilters({ types, filter, onChange }) {
  const [keyword, setKeyword] = useState("");
  return (
    <form
      className="grid items-end gap-4 md:grid-cols-4"
      onSubmit={(e) => {
        e.preventDefault();
        onChange({ keyword: keyword.trim() });
      }}
    >
      <OptionSelect
        name="filter-type"
        label="筛选类型"
        allLabel="全部类型"
        options={types}
        value={filter.mapping_type}
        onChange={(e) => onChange({ mapping_type: e.target.value })}
      />
      <OptionSelect
        name="filter-view"
        label="显示范围"
        options={VIEWS}
        value={filter.view}
        onChange={(e) => onChange({ view: e.target.value })}
      />
      <FormField
        name="filter-keyword"
        label="关键词"
        placeholder="编码或名称"
        value={keyword}
        onChange={(e) => setKeyword(e.target.value)}
      />
      <Button type="submit" variant="outline">查询</Button>
    </form>
  );
}

function useMappingActions(onSaved) {
  const { busy, run } = useAction();
  const act = (action, message) =>
    run(async () => {
      const res = payload(await action());
      toast.success(typeof message === "function" ? message(res) : message);
      onSaved();
    });
  return {
    busy,
    save: (form, id) =>
      act(() => (id ? erpConnectorApi.updateMapping(id, form) : erpConnectorApi.upsertMapping(form)), "映射已保存"),
    toggle: (r) => act(() => erpConnectorApi.updateMapping(r.id, { is_active: !r.is_active }), "状态已更新"),
    remove: (r) => {
      if (window.confirm(`确定删除映射 ${r.erp_code}？`)) {
        act(() => erpConnectorApi.deleteMapping(r.id), "映射已删除");
      }
    },
    importExisting: () =>
      act(
        () => erpConnectorApi.importExistingMappings(),
        (res) => `已导入 ${res.created} 条，跳过已存在 ${res.skipped} 条`
      ),
  };
}

export default function MappingsTab({ meta, canWrite }) {
  const types = meta.mapping_types;
  const [filter, setFilter] = useState({ mapping_type: "", view: "all", keyword: "" });
  const [page, setPage] = useState(1);
  const [editing, setEditing] = useState(null);
  const [summary, setSummary] = useState(null);
  const summaryAction = useAction();

  const fetcher = useCallback(() => erpConnectorApi.listMappings(listParams(filter, page)), [filter, page]);
  const { data, loading, error, reload } = useRemote(fetcher, { items: [] });
  const loadSummary = () =>
    summaryAction.run(async () => setSummary(payload(await erpConnectorApi.unmappedSummary())));
  const actions = useMappingActions(() => {
    setEditing(null);
    reload();
    if (summary) loadSummary();
  });

  const applyFilter = (patch) => {
    setFilter({ ...filter, ...patch });
    setPage(1);
  };
  const edit = (initial) => setEditing({ ...initial, formKey: `${initial.mapping_type}:${initial.erp_code || ""}` });
  const unmapped = filter.view === "unmapped";

  return (
    <div className="space-y-6">
      {editing && (
        <MappingForm
          key={editing.formKey}
          initial={editing}
          types={types}
          busy={actions.busy}
          onSubmit={actions.save}
          onCancel={() => setEditing(null)}
        />
      )}
      <Section
        title="科目与主数据映射"
        actions={
          <>
            <Button size="sm" variant="outline" disabled={summaryAction.busy} onClick={loadSummary}>
              一键汇总未映射项
            </Button>
            {canWrite && (
              <>
                <Button size="sm" variant="outline" disabled={actions.busy} onClick={actions.importExisting}>
                  导入已有科目映射
                </Button>
                <Button size="sm" onClick={() => edit({ mapping_type: filter.mapping_type || "ACCOUNT_SUBJECT" })}>
                  新增映射
                </Button>
              </>
            )}
          </>
        }
      >
        {summary && (
          <UnmappedSummary
            summary={summary}
            types={types}
            onPick={(type) => applyFilter({ mapping_type: type, view: "unmapped" })}
          />
        )}
        <MappingFilters types={types} filter={filter} onChange={applyFilter} />
        <Notice>{error}</Notice>
        <DataTable
          columns={unmapped ? unmappedColumns(types, canWrite, edit) : mappingColumns(types, canWrite, { ...actions, edit })}
          rows={loading ? [] : data.items}
          loading={loading}
          rowKey={(r) => `${r.mapping_type}:${r.erp_code}`}
          empty={unmapped ? "没有未映射项" : "暂无映射"}
        />
        <Pager page={page} total={data.total} pages={data.pages} onChange={setPage} />
      </Section>
    </div>
  );
}
