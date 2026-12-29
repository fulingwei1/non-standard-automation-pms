import { useEffect, useState } from "react";
import { api } from "../../services/api/client";
import { usePermission } from "../../hooks/usePermission";
import { PageHeader } from "../../components/layout";
import "./bridge.css";

const prefix = "/quality-mrb-claim-bridge";
const dispositions = [
  { value: "RETURN_REPLACE", label: "退货换货/补采" },
  { value: "REWORK", label: "厂内返工" },
  { value: "CONCESSION", label: "让步接收(特采)" },
  { value: "SCRAP", label: "报废" },
];
const claimTypes = [
  { value: "RETURN", label: "退货损失" },
  { value: "REWORK_FEE", label: "厂内返工费" },
  { value: "EXPRESS_FREIGHT", label: "加急运费" },
  { value: "SCRAP_LOSS", label: "报废损失" },
];

const moneyText = (v) =>
  v == null || v === ""
    ? "-"
    : "¥" +
      Number(v).toLocaleString("zh-CN", {
        minimumFractionDigits: 2,
        maximumFractionDigits: 2,
      });

const errorText = (e) => {
  const v = e?.response?.data?.detail || e?.response?.data?.message;
  return typeof v === "string" ? v : "请求失败，请刷新后重试";
};

export default function QualityMrbClaimBridge() {
  const { hasPermission, isLoading } = usePermission();
  const [dashboard, setDashboard] = useState(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [selectedNcr, setSelectedNcr] = useState("");
  const [disposition, setDisposition] = useState("RETURN_REPLACE");
  const [risk, setRisk] = useState("");
  const [approverSign, setApproverSign] = useState("");
  const [approverId, setApproverId] = useState("");
  const [reworkHours, setReworkHours] = useState("2");
  const [laborRate, setLaborRate] = useState("80");
  const [materialCost, setMaterialCost] = useState("0");
  const [scrapAmount, setScrapAmount] = useState("0");
  const [claimNcr, setClaimNcr] = useState("");
  const [claimType, setClaimType] = useState("RETURN");
  const [claimAmount, setClaimAmount] = useState("");
  const [claimEvidence, setClaimEvidence] = useState("");

  const load = async () => {
    setError("");
    try {
      const { data } = await api.get(`${prefix}/dashboard`);
      setDashboard(data);
    } catch (e) {
      setError(errorText(e));
    }
  };

  useEffect(() => {
    if (!isLoading && hasPermission("quality:manage")) load();
  }, [isLoading, hasPermission]);

  if (isLoading) return <p className="qmb-muted">正在核对权限…</p>;
  if (!hasPermission("quality:manage")) {
    return <p className="qmb-muted">当前账号缺少 quality:manage 权限。</p>;
  }

  const summary = dashboard?.summary || {};
  const queue = dashboard?.isolation_queue || [];
  const pending = dashboard?.mrb_pending || [];
  const claims = dashboard?.claims || [];
  const coq = dashboard?.coq || {};

  const submitMrb = async () => {
    if (!selectedNcr) return setError("请选择待评审 NCR");
    setBusy(true);
    setError("");
    try {
      await api.post(`${prefix}/mrb/decisions`, {
        ncr_id: Number(selectedNcr),
        disposition,
        risk_assessment: risk || null,
        approver_sign: approverSign || null,
        approver_id: approverId ? Number(approverId) : null,
        rework_hours: Number(reworkHours || 0),
        labor_rate: Number(laborRate || 0),
        material_cost: Number(materialCost || 0),
        scrap_amount: Number(scrapAmount || 0),
        quality_vote: "AGREE",
        engineering_vote: "AGREE",
        purchasing_vote: "AGREE",
        production_vote: "AGREE",
      });
      await load();
    } catch (e) {
      setError(errorText(e));
    } finally {
      setBusy(false);
    }
  };

  const submitClaim = async () => {
    if (!claimNcr || !claimAmount) return setError("请填写索赔 NCR 与金额");
    setBusy(true);
    setError("");
    try {
      await api.post(`${prefix}/claims`, {
        ncr_id: Number(claimNcr),
        claim_type: claimType,
        amount: Number(claimAmount),
        evidence_links: claimEvidence
          ? claimEvidence.split(",").map((s) => s.trim()).filter(Boolean)
          : [],
      });
      await load();
    } catch (e) {
      setError(errorText(e));
    } finally {
      setBusy(false);
    }
  };

  const exportCsv = async () => {
    setBusy(true);
    setError("");
    try {
      const { data } = await api.get(`${prefix}/claims/export.csv`, {
        responseType: "blob",
      });
      const url = URL.createObjectURL(new Blob([data], { type: "text/csv" }));
      const a = document.createElement("a");
      a.href = url;
      a.download = "supplier_quality_claims.csv";
      a.click();
      URL.revokeObjectURL(url);
    } catch (e) {
      setError(errorText(e));
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="qmb space-y-6">
      <PageHeader
        title="质检隔离、MRB 评审与索赔联动"
        description="不合格自动锁库隔离 → MRB 处置闭环 → 供应商索赔与质量失败成本归集"
      />
      {error ? <p className="qmb-error" role="alert">{error}</p> : null}

      <section className="qmb-summary" aria-label="概览">
        <div>
          <span>隔离待处理</span>
          <strong>{summary.isolated_lots ?? 0}</strong>
        </div>
        <div>
          <span>待 MRB</span>
          <strong>{summary.mrb_pending_ncrs ?? 0}</strong>
        </div>
        <div>
          <span>未结索赔</span>
          <strong>{summary.open_claims ?? 0}</strong>
        </div>
        <div>
          <span>COQ 合计</span>
          <strong>{moneyText(summary.coq_total_amount)}</strong>
        </div>
      </section>

      <div className="qmb-grid">
        <section>
          <h2>隔离区待处理队列</h2>
          <div className="qmb-scroll">
            <table>
              <thead>
                <tr>
                  <th>隔离批</th>
                  <th>NCR</th>
                  <th>批次</th>
                  <th>数量</th>
                  <th>锁定</th>
                </tr>
              </thead>
              <tbody>
                {queue.length === 0 ? (
                  <tr>
                    <td colSpan={5}>暂无隔离批次</td>
                  </tr>
                ) : (
                  queue.map((row) => (
                    <tr key={row.isolation?.id}>
                      <td>{row.isolation?.lot_no}</td>
                      <td>{row.ncr?.ncr_no}</td>
                      <td>{row.isolation?.batch_no || "-"}</td>
                      <td>{row.isolation?.qty}</td>
                      <td>{row.isolation?.locked ? "是" : "否"}</td>
                    </tr>
                  ))
                )}
              </tbody>
            </table>
          </div>
        </section>

        <section>
          <h2>MRB 决策工作台</h2>
          <div className="qmb-form">
            <label>
              待评审 NCR
              <select
                value={selectedNcr}
                onChange={(e) => setSelectedNcr(e.target.value)}
              >
                <option value="">请选择</option>
                {pending.map((n) => (
                  <option key={n.id} value={n.id}>
                    {n.ncr_no} / {n.source_type} / qty={n.defect_qty}
                  </option>
                ))}
              </select>
            </label>
            <label>
              处置决议
              <select
                value={disposition}
                onChange={(e) => setDisposition(e.target.value)}
              >
                {dispositions.map((d) => (
                  <option key={d.value} value={d.value}>
                    {d.label}
                  </option>
                ))}
              </select>
            </label>
            {disposition === "CONCESSION" ? (
              <>
                <label>
                  工程风险评估
                  <textarea
                    value={risk}
                    onChange={(e) => setRisk(e.target.value)}
                    rows={3}
                  />
                </label>
                <label>
                  审批人ID
                  <input
                    value={approverId}
                    onChange={(e) => setApproverId(e.target.value)}
                  />
                </label>
                <label>
                  审批人签字
                  <input
                    value={approverSign}
                    onChange={(e) => setApproverSign(e.target.value)}
                  />
                </label>
              </>
            ) : null}
            {disposition === "REWORK" ? (
              <>
                <label>
                  返工工时
                  <input
                    value={reworkHours}
                    onChange={(e) => setReworkHours(e.target.value)}
                  />
                </label>
                <label>
                  工时费率
                  <input
                    value={laborRate}
                    onChange={(e) => setLaborRate(e.target.value)}
                  />
                </label>
                <label>
                  辅料成本
                  <input
                    value={materialCost}
                    onChange={(e) => setMaterialCost(e.target.value)}
                  />
                </label>
              </>
            ) : null}
            {disposition === "SCRAP" ? (
              <label>
                报废金额
                <input
                  value={scrapAmount}
                  onChange={(e) => setScrapAmount(e.target.value)}
                />
              </label>
            ) : null}
            <button type="button" disabled={busy} onClick={submitMrb}>
              提交 MRB 决议
            </button>
          </div>
        </section>

        <section>
          <h2>供应商索赔扣款台账</h2>
          <div className="qmb-form">
            <label>
              NCR ID
              <input
                value={claimNcr}
                onChange={(e) => setClaimNcr(e.target.value)}
              />
            </label>
            <label>
              索赔类型
              <select
                value={claimType}
                onChange={(e) => setClaimType(e.target.value)}
              >
                {claimTypes.map((c) => (
                  <option key={c.value} value={c.value}>
                    {c.label}
                  </option>
                ))}
              </select>
            </label>
            <label>
              金额
              <input
                value={claimAmount}
                onChange={(e) => setClaimAmount(e.target.value)}
              />
            </label>
            <label>
              证据链接(逗号分隔)
              <input
                value={claimEvidence}
                onChange={(e) => setClaimEvidence(e.target.value)}
              />
            </label>
            <div className="qmb-actions">
              <button type="button" disabled={busy} onClick={submitClaim}>
                生成索赔单
              </button>
              <button type="button" disabled={busy} onClick={exportCsv}>
                导出 CSV
              </button>
            </div>
          </div>
          <div className="qmb-scroll">
            <table>
              <thead>
                <tr>
                  <th>单号</th>
                  <th>供应商</th>
                  <th>类型</th>
                  <th>金额</th>
                  <th>确认</th>
                  <th>对账扣减</th>
                </tr>
              </thead>
              <tbody>
                {claims.length === 0 ? (
                  <tr>
                    <td colSpan={6}>暂无索赔单</td>
                  </tr>
                ) : (
                  claims.map((c) => (
                    <tr key={c.id}>
                      <td>{c.claim_no}</td>
                      <td>{c.vendor_id}</td>
                      <td>{c.claim_type}</td>
                      <td>{moneyText(c.amount)}</td>
                      <td>{c.vendor_confirm_status}</td>
                      <td>{c.settlement_deducted ? "Y" : "N"}</td>
                    </tr>
                  ))
                )}
              </tbody>
            </table>
          </div>
        </section>

        <section>
          <h2>项目质量失败成本统计</h2>
          <p className="qmb-muted">
            合计 {moneyText(coq.total_amount)} / 工时 {coq.total_labor_hours || "0.00"}
          </p>
          <div className="qmb-scroll">
            <table>
              <thead>
                <tr>
                  <th>项目</th>
                  <th>金额</th>
                  <th>工时</th>
                  <th>条目数</th>
                </tr>
              </thead>
              <tbody>
                {(coq.by_project || []).length === 0 ? (
                  <tr>
                    <td colSpan={4}>暂无 COQ 归集</td>
                  </tr>
                ) : (
                  (coq.by_project || []).map((row) => (
                    <tr key={String(row.project_id)}>
                      <td>{row.project_id ?? "未关联"}</td>
                      <td>{moneyText(row.amount)}</td>
                      <td>{row.labor_hours}</td>
                      <td>{row.entries}</td>
                    </tr>
                  ))
                )}
              </tbody>
            </table>
          </div>
        </section>
      </div>
    </div>
  );
}
