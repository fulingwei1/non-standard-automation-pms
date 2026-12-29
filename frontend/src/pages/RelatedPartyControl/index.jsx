import { useEffect, useState } from "react";
import { PageHeader } from "../../components/layout";
import { relatedPartyControlApi } from "../../services/api/relatedPartyControl";

const RELATION_TYPES = [
  "控股股东",
  "实控人",
  "董监高及近亲属",
  "控制或参股企业",
  "母子公司",
  "其他",
];

const TXN_TYPES = [
  "关联销售",
  "关联采购",
  "关联租赁",
  "关联担保",
  "费用代付分摊",
  "关联拆借",
];

const ENTITIES = [
  "母公司",
  "金凯博电子",
  "金凯博自动化",
  "费思泰克",
  "新金玖",
  "博纳香港",
];

const NATURES = [
  "内部采购",
  "内部销售",
  "代收代付",
  "统借统还",
  "费用分摊",
  "资金拆借",
];

function downloadBlob(blob, filename) {
  const url = window.URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = filename;
  a.click();
  window.URL.revokeObjectURL(url);
}

export default function RelatedPartyControlPage() {
  const [tab, setTab] = useState("parties");
  const [parties, setParties] = useState([]);
  const [transactions, setTransactions] = useState([]);
  const [ledgers, setLedgers] = useState([]);
  const [alerts, setAlerts] = useState([]);
  const [error, setError] = useState("");
  const [message, setMessage] = useState("");
  const [loading, setLoading] = useState(false);

  const [partyForm, setPartyForm] = useState({
    party_name: "",
    unified_social_credit_code: "",
    relation_type: "母子公司",
    recognition_date: new Date().toISOString().slice(0, 10),
    is_controlling_shareholder: false,
    penetration_note: "",
  });

  const [txnForm, setTxnForm] = useState({
    related_party_id: "",
    transaction_type: "关联采购",
    contract_no: "",
    amount_tax_incl: "",
    amount_tax_excl: "",
    pricing_basis: "市场公开价",
    comparable_avg_price: "",
    transaction_date: new Date().toISOString().slice(0, 10),
  });

  const [ledgerForm, setLedgerForm] = useState({
    from_entity: "母公司",
    to_entity: "金凯博电子",
    business_nature: "内部采购",
    amount: "",
    start_date: new Date().toISOString().slice(0, 10),
    end_date: "",
    related_party_id: "",
    is_non_operating: false,
  });

  const loadAll = async () => {
    setLoading(true);
    setError("");
    try {
      const [p, t, l, a] = await Promise.all([
        relatedPartyControlApi.listParties({ page: 1, page_size: 50 }),
        relatedPartyControlApi.listTransactions({ page: 1, page_size: 50 }),
        relatedPartyControlApi.listFundLedgers({ page: 1, page_size: 50 }),
        relatedPartyControlApi.listFundAlerts({ page: 1, page_size: 50 }),
      ]);
      setParties(p.data?.items || []);
      setTransactions(t.data?.items || []);
      setLedgers(l.data?.items || []);
      setAlerts(a.data?.items || []);
    } catch (e) {
      setError(e.response?.data?.detail || e.message || "加载失败");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadAll();
  }, []);

  const onCreateParty = async (e) => {
    e.preventDefault();
    setError("");
    setMessage("");
    try {
      await relatedPartyControlApi.createParty({
        ...partyForm,
        is_controlling_shareholder: Boolean(partyForm.is_controlling_shareholder),
      });
      setMessage("关联方已创建");
      await loadAll();
    } catch (err) {
      setError(err.response?.data?.detail || "创建关联方失败");
    }
  };

  const onCreateTxn = async (e) => {
    e.preventDefault();
    setError("");
    setMessage("");
    try {
      const payload = {
        ...txnForm,
        related_party_id: Number(txnForm.related_party_id),
        amount_tax_incl: Number(txnForm.amount_tax_incl),
        amount_tax_excl: Number(txnForm.amount_tax_excl),
        comparable_avg_price: txnForm.comparable_avg_price
          ? Number(txnForm.comparable_avg_price)
          : null,
      };
      const res = await relatedPartyControlApi.createTransaction(payload);
      const row = res.data;
      setMessage(
        row.requires_graded_approval
          ? `关联交易已创建，触发${row.approval_level}分级审批（偏差率 ${row.price_variance_pct ?? "-"}%）`
          : "关联交易已创建"
      );
      await loadAll();
    } catch (err) {
      setError(err.response?.data?.detail || "创建关联交易失败");
    }
  };

  const onApprove = async (id) => {
    setError("");
    try {
      await relatedPartyControlApi.approveTransaction(id, {
        approval_passed: true,
        recused_approvers: [],
        note: "董事会/财务总监审议通过，已记录回避表决核查",
      });
      setMessage(`交易 #${id} 已审批通过`);
      await loadAll();
    } catch (err) {
      setError(err.response?.data?.detail || "审批失败");
    }
  };

  const onSettleTxn = async (id) => {
    setError("");
    try {
      await relatedPartyControlApi.settleTransaction(id);
      setMessage(`交易 #${id} 已结算`);
      await loadAll();
    } catch (err) {
      setError(err.response?.data?.detail || "结算失败");
    }
  };

  const onCreateLedger = async (e) => {
    e.preventDefault();
    setError("");
    setMessage("");
    try {
      await relatedPartyControlApi.createFundLedger({
        ...ledgerForm,
        amount: Number(ledgerForm.amount),
        related_party_id: ledgerForm.related_party_id
          ? Number(ledgerForm.related_party_id)
          : null,
        end_date: ledgerForm.end_date || null,
        is_non_operating: Boolean(ledgerForm.is_non_operating),
      });
      setMessage("资金往来已登记");
      await loadAll();
    } catch (err) {
      setError(err.response?.data?.detail || "资金往来创建失败（可能触发红线拦截）");
      await loadAll();
    }
  };

  const onExport = async (kind, fmt) => {
    try {
      let res;
      let name;
      if (kind === "parties") {
        res = await relatedPartyControlApi.exportRelatedParties(fmt);
        name = `related_parties.${fmt}`;
      } else if (kind === "fairness") {
        res = await relatedPartyControlApi.exportFairness(fmt);
        name = `related_party_fairness.${fmt}`;
      } else {
        res = await relatedPartyControlApi.exportFundLedgers(fmt);
        name = `intercompany_fund_ledgers.${fmt}`;
      }
      downloadBlob(res.data, name);
    } catch (err) {
      setError(err.response?.data?.detail || "导出失败");
    }
  };

  return (
    <div className="space-y-6">
      <PageHeader
        title="关联方及资金往来管控"
        description="北交所 IPO 内控：关联方名录、公允性门禁、资金占用红线（ZG-123~129 / ZG-157）"
      />

      {error ? (
        <div className="rounded border border-red-300 bg-red-50 px-4 py-3 text-sm text-red-700">
          {error}
        </div>
      ) : null}
      {message ? (
        <div className="rounded border border-emerald-300 bg-emerald-50 px-4 py-3 text-sm text-emerald-700">
          {message}
        </div>
      ) : null}

      <div className="flex flex-wrap gap-2">
        {[
          ["parties", "关联方名录"],
          ["transactions", "关联交易"],
          ["funds", "资金往来"],
          ["alerts", "红线告警"],
          ["exports", "审计导出"],
        ].map(([key, label]) => (
          <button
            key={key}
            type="button"
            className={`rounded px-3 py-1.5 text-sm ${
              tab === key
                ? "bg-slate-800 text-white"
                : "bg-slate-100 text-slate-700"
            }`}
            onClick={() => setTab(key)}
          >
            {label}
          </button>
        ))}
        <button
          type="button"
          className="ml-auto rounded bg-slate-200 px-3 py-1.5 text-sm"
          onClick={loadAll}
          disabled={loading}
        >
          {loading ? "刷新中…" : "刷新"}
        </button>
      </div>

      {tab === "parties" ? (
        <div className="grid gap-6 lg:grid-cols-2">
          <form className="space-y-3 rounded border p-4" onSubmit={onCreateParty}>
            <h3 className="font-medium">新增关联方认定</h3>
            <input
              className="w-full rounded border px-3 py-2 text-sm"
              placeholder="关联方名称"
              value={partyForm.party_name}
              onChange={(e) =>
                setPartyForm({ ...partyForm, party_name: e.target.value })
              }
              required
            />
            <input
              className="w-full rounded border px-3 py-2 text-sm"
              placeholder="统一社会信用代码"
              value={partyForm.unified_social_credit_code}
              onChange={(e) =>
                setPartyForm({
                  ...partyForm,
                  unified_social_credit_code: e.target.value,
                })
              }
            />
            <select
              className="w-full rounded border px-3 py-2 text-sm"
              value={partyForm.relation_type}
              onChange={(e) =>
                setPartyForm({ ...partyForm, relation_type: e.target.value })
              }
            >
              {RELATION_TYPES.map((t) => (
                <option key={t} value={t}>
                  {t}
                </option>
              ))}
            </select>
            <input
              type="date"
              className="w-full rounded border px-3 py-2 text-sm"
              value={partyForm.recognition_date}
              onChange={(e) =>
                setPartyForm({ ...partyForm, recognition_date: e.target.value })
              }
              required
            />
            <label className="flex items-center gap-2 text-sm">
              <input
                type="checkbox"
                checked={partyForm.is_controlling_shareholder}
                onChange={(e) =>
                  setPartyForm({
                    ...partyForm,
                    is_controlling_shareholder: e.target.checked,
                  })
                }
              />
              控股股东/实控人及其关联方
            </label>
            <textarea
              className="w-full rounded border px-3 py-2 text-sm"
              placeholder="穿透持股或任职说明"
              value={partyForm.penetration_note}
              onChange={(e) =>
                setPartyForm({ ...partyForm, penetration_note: e.target.value })
              }
            />
            <button
              type="submit"
              className="rounded bg-slate-800 px-4 py-2 text-sm text-white"
            >
              保存认定
            </button>
          </form>
          <div className="overflow-auto rounded border">
            <table className="min-w-full text-left text-sm">
              <thead className="bg-slate-50">
                <tr>
                  <th className="px-3 py-2">名称</th>
                  <th className="px-3 py-2">关系</th>
                  <th className="px-3 py-2">状态</th>
                  <th className="px-3 py-2">认定日</th>
                </tr>
              </thead>
              <tbody>
                {parties.map((p) => (
                  <tr key={p.id} className="border-t">
                    <td className="px-3 py-2">{p.party_name}</td>
                    <td className="px-3 py-2">{p.relation_type}</td>
                    <td className="px-3 py-2">{p.status}</td>
                    <td className="px-3 py-2">{p.recognition_date}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      ) : null}

      {tab === "transactions" ? (
        <div className="grid gap-6 lg:grid-cols-2">
          <form className="space-y-3 rounded border p-4" onSubmit={onCreateTxn}>
            <h3 className="font-medium">登记关联交易</h3>
            <select
              className="w-full rounded border px-3 py-2 text-sm"
              value={txnForm.related_party_id}
              onChange={(e) =>
                setTxnForm({ ...txnForm, related_party_id: e.target.value })
              }
              required
            >
              <option value="">选择关联方</option>
              {parties.map((p) => (
                <option key={p.id} value={p.id}>
                  {p.party_name}
                </option>
              ))}
            </select>
            <select
              className="w-full rounded border px-3 py-2 text-sm"
              value={txnForm.transaction_type}
              onChange={(e) =>
                setTxnForm({ ...txnForm, transaction_type: e.target.value })
              }
            >
              {TXN_TYPES.map((t) => (
                <option key={t} value={t}>
                  {t}
                </option>
              ))}
            </select>
            <input
              className="w-full rounded border px-3 py-2 text-sm"
              placeholder="合同号"
              value={txnForm.contract_no}
              onChange={(e) =>
                setTxnForm({ ...txnForm, contract_no: e.target.value })
              }
            />
            <input
              className="w-full rounded border px-3 py-2 text-sm"
              placeholder="含税金额"
              value={txnForm.amount_tax_incl}
              onChange={(e) =>
                setTxnForm({ ...txnForm, amount_tax_incl: e.target.value })
              }
              required
            />
            <input
              className="w-full rounded border px-3 py-2 text-sm"
              placeholder="未税金额"
              value={txnForm.amount_tax_excl}
              onChange={(e) =>
                setTxnForm({ ...txnForm, amount_tax_excl: e.target.value })
              }
              required
            />
            <input
              className="w-full rounded border px-3 py-2 text-sm"
              placeholder="可比非关联均价"
              value={txnForm.comparable_avg_price}
              onChange={(e) =>
                setTxnForm({ ...txnForm, comparable_avg_price: e.target.value })
              }
            />
            <input
              type="date"
              className="w-full rounded border px-3 py-2 text-sm"
              value={txnForm.transaction_date}
              onChange={(e) =>
                setTxnForm({ ...txnForm, transaction_date: e.target.value })
              }
              required
            />
            <button
              type="submit"
              className="rounded bg-slate-800 px-4 py-2 text-sm text-white"
            >
              提交台账
            </button>
          </form>
          <div className="overflow-auto rounded border">
            <table className="min-w-full text-left text-sm">
              <thead className="bg-slate-50">
                <tr>
                  <th className="px-3 py-2">类型</th>
                  <th className="px-3 py-2">未税金额</th>
                  <th className="px-3 py-2">偏差%</th>
                  <th className="px-3 py-2">审批层</th>
                  <th className="px-3 py-2">状态</th>
                  <th className="px-3 py-2">操作</th>
                </tr>
              </thead>
              <tbody>
                {transactions.map((t) => (
                  <tr key={t.id} className="border-t">
                    <td className="px-3 py-2">{t.transaction_type}</td>
                    <td className="px-3 py-2">{t.amount_tax_excl}</td>
                    <td className="px-3 py-2">{t.price_variance_pct ?? "-"}</td>
                    <td className="px-3 py-2">{t.approval_level}</td>
                    <td className="px-3 py-2">{t.status}</td>
                    <td className="space-x-2 px-3 py-2">
                      {t.requires_graded_approval && t.status === "PENDING_APPROVAL" ? (
                        <button
                          type="button"
                          className="text-blue-600"
                          onClick={() => onApprove(t.id)}
                        >
                          审批
                        </button>
                      ) : null}
                      {["APPROVED", "DRAFT"].includes(t.status) ? (
                        <button
                          type="button"
                          className="text-emerald-700"
                          onClick={() => onSettleTxn(t.id)}
                        >
                          结算
                        </button>
                      ) : null}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      ) : null}

      {tab === "funds" ? (
        <div className="grid gap-6 lg:grid-cols-2">
          <form className="space-y-3 rounded border p-4" onSubmit={onCreateLedger}>
            <h3 className="font-medium">登记母子公司资金往来</h3>
            <select
              className="w-full rounded border px-3 py-2 text-sm"
              value={ledgerForm.from_entity}
              onChange={(e) =>
                setLedgerForm({ ...ledgerForm, from_entity: e.target.value })
              }
            >
              {ENTITIES.map((e) => (
                <option key={e} value={e}>
                  {e}
                </option>
              ))}
            </select>
            <select
              className="w-full rounded border px-3 py-2 text-sm"
              value={ledgerForm.to_entity}
              onChange={(e) =>
                setLedgerForm({ ...ledgerForm, to_entity: e.target.value })
              }
            >
              {ENTITIES.map((e) => (
                <option key={e} value={e}>
                  {e}
                </option>
              ))}
            </select>
            <select
              className="w-full rounded border px-3 py-2 text-sm"
              value={ledgerForm.business_nature}
              onChange={(e) =>
                setLedgerForm({ ...ledgerForm, business_nature: e.target.value })
              }
            >
              {NATURES.map((n) => (
                <option key={n} value={n}>
                  {n}
                </option>
              ))}
            </select>
            <input
              className="w-full rounded border px-3 py-2 text-sm"
              placeholder="发生额"
              value={ledgerForm.amount}
              onChange={(e) =>
                setLedgerForm({ ...ledgerForm, amount: e.target.value })
              }
              required
            />
            <select
              className="w-full rounded border px-3 py-2 text-sm"
              value={ledgerForm.related_party_id}
              onChange={(e) =>
                setLedgerForm({ ...ledgerForm, related_party_id: e.target.value })
              }
            >
              <option value="">关联方（可选）</option>
              {parties.map((p) => (
                <option key={p.id} value={p.id}>
                  {p.party_name}
                </option>
              ))}
            </select>
            <label className="flex items-center gap-2 text-sm text-red-700">
              <input
                type="checkbox"
                checked={ledgerForm.is_non_operating}
                onChange={(e) =>
                  setLedgerForm({
                    ...ledgerForm,
                    is_non_operating: e.target.checked,
                  })
                }
              />
              非经营性资金占用（勾选将触发红线阻断）
            </label>
            <input
              type="date"
              className="w-full rounded border px-3 py-2 text-sm"
              value={ledgerForm.start_date}
              onChange={(e) =>
                setLedgerForm({ ...ledgerForm, start_date: e.target.value })
              }
              required
            />
            <input
              type="date"
              className="w-full rounded border px-3 py-2 text-sm"
              value={ledgerForm.end_date}
              onChange={(e) =>
                setLedgerForm({ ...ledgerForm, end_date: e.target.value })
              }
            />
            <button
              type="submit"
              className="rounded bg-slate-800 px-4 py-2 text-sm text-white"
            >
              登记往来
            </button>
          </form>
          <div className="overflow-auto rounded border">
            <table className="min-w-full text-left text-sm">
              <thead className="bg-slate-50">
                <tr>
                  <th className="px-3 py-2">主体</th>
                  <th className="px-3 py-2">性质</th>
                  <th className="px-3 py-2">余额</th>
                  <th className="px-3 py-2">状态</th>
                </tr>
              </thead>
              <tbody>
                {ledgers.map((l) => (
                  <tr
                    key={l.id}
                    className={`border-t ${
                      l.status === "OVERDUE" ? "bg-red-50 text-red-700" : ""
                    }`}
                  >
                    <td className="px-3 py-2">
                      {l.from_entity} → {l.to_entity}
                    </td>
                    <td className="px-3 py-2">{l.business_nature}</td>
                    <td className="px-3 py-2">{l.balance}</td>
                    <td className="px-3 py-2">{l.status}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      ) : null}

      {tab === "alerts" ? (
        <div className="overflow-auto rounded border">
          <table className="min-w-full text-left text-sm">
            <thead className="bg-slate-50">
              <tr>
                <th className="px-3 py-2">级别</th>
                <th className="px-3 py-2">类型</th>
                <th className="px-3 py-2">内容</th>
                <th className="px-3 py-2">已阻断</th>
              </tr>
            </thead>
            <tbody>
              {alerts.map((a) => (
                <tr key={a.id} className="border-t bg-red-50">
                  <td className="px-3 py-2">{a.alert_level}</td>
                  <td className="px-3 py-2">{a.alert_type}</td>
                  <td className="px-3 py-2">{a.message}</td>
                  <td className="px-3 py-2">{a.blocked ? "是" : "否"}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : null}

      {tab === "exports" ? (
        <div className="flex flex-wrap gap-3">
          <button
            type="button"
            className="rounded border px-4 py-2 text-sm"
            onClick={() => onExport("parties", "json")}
          >
            导出关联方清单 JSON
          </button>
          <button
            type="button"
            className="rounded border px-4 py-2 text-sm"
            onClick={() => onExport("parties", "csv")}
          >
            导出关联方清单 CSV
          </button>
          <button
            type="button"
            className="rounded border px-4 py-2 text-sm"
            onClick={() => onExport("fairness", "json")}
          >
            导出公允性比对表 JSON
          </button>
          <button
            type="button"
            className="rounded border px-4 py-2 text-sm"
            onClick={() => onExport("fairness", "csv")}
          >
            导出公允性比对表 CSV
          </button>
          <button
            type="button"
            className="rounded border px-4 py-2 text-sm"
            onClick={() => onExport("funds", "json")}
          >
            导出资金往来对账表 JSON
          </button>
          <button
            type="button"
            className="rounded border px-4 py-2 text-sm"
            onClick={() => onExport("funds", "csv")}
          >
            导出资金往来对账表 CSV
          </button>
        </div>
      ) : null}
    </div>
  );
}
