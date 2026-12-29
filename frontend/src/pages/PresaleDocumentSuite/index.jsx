import { useEffect, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { AlertTriangle, CheckCircle2, CircleDashed, RefreshCw } from "lucide-react";
import { documentSuite as api } from "../../services/presaleDocumentSuite";
import { PageHeader } from "../../components/layout";

const STATE_STYLE = {
  OK: "border-emerald-300 bg-emerald-50 text-emerald-800",
  MISSING: "border-slate-200 bg-slate-50 text-slate-500",
  OUT_OF_SYNC: "border-amber-300 bg-amber-50 text-amber-900",
};

function StateIcon({ state }) {
  if (state === "OK") return <CheckCircle2 className="h-4 w-4" />;
  if (state === "OUT_OF_SYNC") return <AlertTriangle className="h-4 w-4" />;
  return <CircleDashed className="h-4 w-4" />;
}

function ChainBar({ chain }) {
  return (
    <div className="grid gap-3 md:grid-cols-5">
      {(chain || []).map((step) => (
        <div
          key={step.key}
          className={`rounded-lg border px-3 py-3 ${STATE_STYLE[step.state] || STATE_STYLE.MISSING}`}
        >
          <div className="mb-1 flex items-center gap-2 text-sm font-medium">
            <StateIcon state={step.state} />
            {step.title}
          </div>
          <div className="text-xs opacity-80">{step.label}</div>
          {step.status ? (
            <div className="mt-1 text-xs">状态：{step.status}</div>
          ) : null}
          {(step.out_of_sync_reasons || []).slice(0, 2).map((reason) => (
            <div key={reason.code || reason.message} className="mt-1 text-xs">
              {reason.message}
            </div>
          ))}
        </div>
      ))}
    </div>
  );
}

function RedlineCards({ deviations }) {
  if (!deviations?.length) {
    return <p className="text-sm text-slate-500">未检出红线偏离。</p>;
  }
  return (
    <div className="space-y-2">
      {deviations.map((item) => (
        <div
          key={item.code}
          className="rounded-md border border-red-300 bg-red-50 px-3 py-2 text-sm text-red-900"
        >
          <div className="font-medium">
            [{item.severity}] {item.code}
            {item.needs_special_approval ? " · 需特批" : ""}
          </div>
          <div>{item.message}</div>
        </div>
      ))}
    </div>
  );
}

export default function PresaleDocumentSuitePage() {
  const [params, setParams] = useSearchParams();
  const [opportunityId, setOpportunityId] = useState(params.get("opportunity_id") || "");
  const [suite, setSuite] = useState(null);
  const [quoteId, setQuoteId] = useState("");
  const [templateId, setTemplateId] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [contentJson, setContentJson] = useState("");

  async function load(id = opportunityId) {
    if (!id) return;
    setBusy(true);
    setError("");
    try {
      const data = await api.suite(Number(id));
      setSuite(data);
      if (data.quote?.id) setQuoteId(String(data.quote.id));
      if (data.technical_agreement) {
        setContentJson(JSON.stringify(data.technical_agreement.content || {}, null, 2));
      }
      setParams({ opportunity_id: String(id) });
    } catch (e) {
      setError(e?.response?.data?.detail || e.message || "加载失败");
      setSuite(null);
    } finally {
      setBusy(false);
    }
  }

  useEffect(() => {
    const initialId = params.get("opportunity_id");
    if (!initialId) return undefined;
    let cancelled = false;
    (async () => {
      setBusy(true);
      setError("");
      try {
        const data = await api.suite(Number(initialId));
        if (cancelled) return;
        setSuite(data);
        if (data.quote?.id) setQuoteId(String(data.quote.id));
        if (data.technical_agreement) {
          setContentJson(JSON.stringify(data.technical_agreement.content || {}, null, 2));
        }
      } catch (e) {
        if (!cancelled) {
          setError(e?.response?.data?.detail || e.message || "加载失败");
        }
      } finally {
        if (!cancelled) setBusy(false);
      }
    })();
    return () => {
      cancelled = true;
    };
  }, [params]);

  async function run(action) {
    setBusy(true);
    setError("");
    try {
      await action();
      await load(opportunityId);
    } catch (e) {
      setError(e?.response?.data?.detail || e.message || "操作失败");
    } finally {
      setBusy(false);
    }
  }

  const agreement = suite?.technical_agreement;
  const draft = suite?.contract_draft;

  return (
    <div className="space-y-6">
      <PageHeader
        title="售前五件套"
        description="需求冻结 → 技术方案 → 报价方案 → 技术协议 → 商务合同 同源联动"
      />

      <div className="flex flex-wrap items-end gap-3">
        <label className="text-sm">
          商机 ID
          <input
            className="ml-2 rounded border px-2 py-1"
            value={opportunityId}
            onChange={(e) => setOpportunityId(e.target.value)}
          />
        </label>
        <button
          className="rounded bg-slate-900 px-3 py-1.5 text-sm text-white disabled:opacity-50"
          disabled={busy || !opportunityId}
          onClick={() => load(opportunityId)}
        >
          加载五件套
        </button>
        <Link className="text-sm text-teal-700 underline" to="/presales/lifecycle">
          返回售前到交付
        </Link>
      </div>

      {error ? (
        <div className="rounded border border-red-200 bg-red-50 px-3 py-2 text-sm text-red-800">
          {error}
        </div>
      ) : null}

      {suite ? (
        <>
          <section className="space-y-3">
            <div className="flex items-center justify-between">
              <h2 className="text-base font-semibold">
                {suite.opportunity_name || `商机 #${suite.opportunity_id}`}
              </h2>
              <div className="flex gap-2">
                <button
                  className="inline-flex items-center gap-1 rounded border px-2 py-1 text-sm"
                  disabled={busy}
                  onClick={() =>
                    run(() => api.detectDrift(suite.opportunity_id))
                  }
                >
                  <RefreshCw className="h-3.5 w-3.5" />
                  失步检测
                </button>
                <button
                  className="rounded border px-2 py-1 text-sm"
                  disabled={busy}
                  onClick={() =>
                    run(() =>
                      api.regenerate(suite.opportunity_id, {
                        target: "all",
                        quote_id: quoteId ? Number(quoteId) : undefined,
                        contract_template_id: templateId
                          ? Number(templateId)
                          : undefined,
                      }),
                    )
                  }
                >
                  一键重拟
                </button>
              </div>
            </div>
            <ChainBar chain={suite.chain} />
          </section>

          <section className="grid gap-6 lg:grid-cols-2">
            <div className="space-y-3 rounded-lg border p-4">
              <h3 className="font-semibold">技术协议</h3>
              <div className="flex flex-wrap gap-2">
                <button
                  className="rounded bg-teal-700 px-3 py-1.5 text-sm text-white"
                  disabled={busy}
                  onClick={() =>
                    run(() =>
                      api.generateAgreement({
                        opportunity_id: suite.opportunity_id,
                        force_new: false,
                      }),
                    )
                  }
                >
                  一键自动拟定
                </button>
                {agreement ? (
                  <>
                    <button
                      className="rounded border px-3 py-1.5 text-sm"
                      disabled={busy}
                      onClick={() =>
                        run(() => api.submitAgreementReview(agreement.id))
                      }
                    >
                      提交评审
                    </button>
                    <button
                      className="rounded border px-3 py-1.5 text-sm"
                      disabled={busy}
                      onClick={() =>
                        run(() => api.finalizeAgreement(agreement.id))
                      }
                    >
                      定稿
                    </button>
                    <button
                      className="rounded border px-3 py-1.5 text-sm"
                      disabled={busy}
                      onClick={() =>
                        run(() => api.syncAcceptance(agreement.id))
                      }
                    >
                      回写验收基线
                    </button>
                    <button
                      className="rounded border px-3 py-1.5 text-sm"
                      onClick={() => api.exportAgreement(agreement.id, "docx")}
                    >
                      导出 Word
                    </button>
                    <button
                      className="rounded border px-3 py-1.5 text-sm"
                      onClick={() => api.exportAgreement(agreement.id, "pdf")}
                    >
                      导出 PDF
                    </button>
                  </>
                ) : null}
              </div>
              {agreement ? (
                <>
                  <p className="text-sm text-slate-600">
                    {agreement.title} · V{agreement.version_no} · {agreement.status} ·{" "}
                    {agreement.sync_status}
                  </p>
                  <textarea
                    className="h-56 w-full rounded border p-2 font-mono text-xs"
                    value={contentJson}
                    onChange={(e) => setContentJson(e.target.value)}
                  />
                  <button
                    className="rounded border px-3 py-1.5 text-sm"
                    disabled={busy}
                    onClick={() =>
                      run(() =>
                        api.updateAgreementContent(
                          agreement.id,
                          JSON.parse(contentJson),
                        ),
                      )
                    }
                  >
                    保存条款编辑
                  </button>
                </>
              ) : (
                <p className="text-sm text-slate-500">尚未生成技术协议。</p>
              )}
            </div>

            <div className="space-y-3 rounded-lg border p-4">
              <h3 className="font-semibold">商务合同草稿</h3>
              <div className="flex flex-wrap items-end gap-2">
                <label className="text-sm">
                  报价 ID
                  <input
                    className="ml-2 w-24 rounded border px-2 py-1"
                    value={quoteId}
                    onChange={(e) => setQuoteId(e.target.value)}
                  />
                </label>
                <label className="text-sm">
                  模板 ID
                  <input
                    className="ml-2 w-24 rounded border px-2 py-1"
                    value={templateId}
                    onChange={(e) => setTemplateId(e.target.value)}
                  />
                </label>
                <button
                  className="rounded bg-teal-700 px-3 py-1.5 text-sm text-white"
                  disabled={busy || !quoteId}
                  onClick={() =>
                    run(() =>
                      api.generateContractDraft({
                        opportunity_id: suite.opportunity_id,
                        quote_id: Number(quoteId),
                        contract_template_id: templateId
                          ? Number(templateId)
                          : undefined,
                      }),
                    )
                  }
                >
                  选模板一键拟定
                </button>
              </div>
              {draft ? (
                <>
                  <p className="text-sm text-slate-600">
                    {draft.title} · V{draft.version_no} · {draft.status} ·{" "}
                    {draft.sync_status}
                  </p>
                  <RedlineCards deviations={draft.redline_deviations} />
                  <div className="flex flex-wrap gap-2">
                    <button
                      className="rounded border px-3 py-1.5 text-sm"
                      onClick={() => api.exportContractDraft(draft.id, "docx")}
                    >
                      导出 Word
                    </button>
                    <button
                      className="rounded border px-3 py-1.5 text-sm"
                      onClick={() => api.exportContractDraft(draft.id, "pdf")}
                    >
                      导出 PDF
                    </button>
                    <button
                      className="rounded border px-3 py-1.5 text-sm"
                      disabled={busy}
                      onClick={() =>
                        run(() =>
                          api.convertContractDraft(draft.id, {
                            allow_special_approval: Boolean(
                              draft.has_blocking_deviation,
                            ),
                            skip_g3_validation: false,
                          }),
                        )
                      }
                    >
                      一键转正式合同
                    </button>
                  </div>
                  {draft.formal_contract_id ? (
                    <p className="text-sm text-emerald-700">
                      已转正式合同 #{draft.formal_contract_id}
                    </p>
                  ) : null}
                </>
              ) : (
                <p className="text-sm text-slate-500">尚未生成商务合同草稿。</p>
              )}
            </div>
          </section>
        </>
      ) : null}
    </div>
  );
}
