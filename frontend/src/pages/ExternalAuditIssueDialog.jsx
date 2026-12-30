const SCOPE_OPTIONS = [
  { code: "revenue", label: "收入确认" },
  { code: "inventory", label: "存货核查" },
  { code: "voucher", label: "凭证查阅" },
  { code: "workpaper", label: "底稿中心" },
  { code: "ai_evidence", label: "AI 证据" },
  { code: "rd_compliance", label: "研发合规" },
];

const FIELD_CLASS =
  "form-control-theme mt-1 w-full rounded border border-slate-200 bg-white px-2 py-1 text-slate-900 dark:border-slate-700 dark:bg-slate-900 dark:text-slate-100";

/** 签发外部只读授权的表单弹窗 */
export default function ExternalAuditIssueDialog({ form, setForm, onSubmit, onCancel }) {
  const bindField = (name) => ({
    className: FIELD_CLASS,
    value: form[name],
    onChange: (e) => setForm((p) => ({ ...p, [name]: e.target.value })),
  });

  const toggleScope = (code) => {
    setForm((prev) => {
      const exists = prev.scopes.includes(code);
      return {
        ...prev,
        scopes: exists ? prev.scopes.filter((s) => s !== code) : [...prev.scopes, code],
      };
    });
  };

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/40 p-4">
      <form
        className="max-h-[90vh] w-full max-w-xl overflow-y-auto rounded border border-border bg-card p-5 text-foreground shadow-lg"
        onSubmit={onSubmit}
        data-testid="issue-grant-dialog"
      >
        <h3 className="text-lg font-semibold text-foreground">签发外部只读授权</h3>
        <div className="mt-4 space-y-3">
          <label className="block text-sm">
            机构名称
            <input required {...bindField("org_name")} />
          </label>
          <label className="block text-sm">
            中介类型
            <select {...bindField("intermediary_type")}>
              <option value="BROKER">券商 BROKER</option>
              <option value="CPA">会计师 CPA</option>
              <option value="LAWYER">律师 LAWYER</option>
              <option value="OTHER">其他 OTHER</option>
            </select>
          </label>
          <label className="block text-sm">
            访客姓名
            <input required {...bindField("visitor_name")} />
          </label>
          <label className="block text-sm">
            访客邮箱
            <input required type="email" {...bindField("visitor_email")} />
          </label>
          <div className="text-sm">
            <div className="mb-1">核查范围</div>
            <div className="flex flex-wrap gap-2">
              {SCOPE_OPTIONS.map((opt) => (
                <label key={opt.code} className="inline-flex items-center gap-1 text-xs">
                  <input
                    type="checkbox"
                    className="accent-primary"
                    checked={form.scopes.includes(opt.code)}
                    onChange={() => toggleScope(opt.code)}
                  />
                  {opt.label}
                </label>
              ))}
            </div>
          </div>
          <label className="block text-sm">
            脱敏级别
            <select {...bindField("mask_level")}>
              <option value="STANDARD">STANDARD</option>
              <option value="STRICT">STRICT</option>
              <option value="NONE">NONE</option>
            </select>
          </label>
          <label className="block text-sm">
            有效天数
            <input type="number" min={1} max={365} {...bindField("days_valid")} />
          </label>
        </div>
        <div className="mt-5 flex justify-end gap-2">
          <button
            type="button"
            className="rounded border border-border px-3 py-2 text-sm text-foreground hover:bg-surface-200"
            onClick={onCancel}
          >
            取消
          </button>
          <button
            type="submit"
            className="rounded bg-primary px-3 py-2 text-sm text-primary-foreground hover:bg-primary/90 disabled:opacity-50"
            disabled={!form.scopes.length}
          >
            签发
          </button>
        </div>
      </form>
    </div>
  );
}
