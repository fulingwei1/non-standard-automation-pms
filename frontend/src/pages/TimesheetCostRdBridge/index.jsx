import { useEffect, useState } from "react";
import { api } from "../../services/api/client";
import { usePermission } from "../../hooks/usePermission";
import "./bridge.css";

const prefix = "/timesheet-cost-rd-bridge";

const currentMonth = () => {
  const d = new Date();
  return d.getFullYear() + "-" + String(d.getMonth() + 1).padStart(2, "0");
};

const money = (v) =>
  v == null
    ? "—"
    : "¥" +
      Number(v).toLocaleString("zh-CN", {
        minimumFractionDigits: 2,
        maximumFractionDigits: 2,
      });

const errorText = (e) => {
  const v = e.response?.data?.detail || e.response?.data?.message;
  return typeof v === "string" ? v : "请求失败，请刷新后重试";
};

function Table({ head, children }) {
  return (
    <div className="tcrb-scroll" tabIndex={0}>
      <table>
        <thead>
          <tr>
            {head.map((v) => (
              <th key={v}>{v}</th>
            ))}
          </tr>
        </thead>
        <tbody>{children}</tbody>
      </table>
    </div>
  );
}

export default function TimesheetCostRdBridge() {
  const { hasPermission, isLoading } = usePermission();
  const [month, setMonth] = useState(currentMonth);
  if (isLoading) return <p>正在核对权限…</p>;
  if (!hasPermission("cost:manage")) {
    return <p>当前账号缺少成本管理权限，无法查看工时成本与研发归集联动。</p>;
  }
  return (
    <div className="tcrb">
      <div className="tcrb-header">
        <div>
          <h1>工时成本与研发归集联动</h1>
          <p>
            审批通过自动分流客户项目人工与研发课题费用；支持未入账核对、超工时预警与
            IPO 研发人工底稿导出。
          </p>
        </div>
        <label>
          会计月份
          <input
            type="month"
            min="2000-01"
            max="2099-12"
            value={month}
            onChange={(e) => setMonth(e.target.value)}
          />
        </label>
      </div>
      {month && <Workspace key={month} month={month} />}
    </div>
  );
}

function Workspace({ month }) {
  const [overview, setOverview] = useState(null);
  const [unposted, setUnposted] = useState([]);
  const [alerts, setAlerts] = useState([]);
  const [err, setErr] = useState("");
  const [busy, setBusy] = useState(false);

  const load = async () => {
    setErr("");
    try {
      const [m, u, a] = await Promise.all([
        api.get(`${prefix}/monthly`, { params: { period: month } }),
        api.get(`${prefix}/unposted`, { params: { period: month } }),
        api.get(`${prefix}/alerts`, { params: { period: month } }),
      ]);
      setOverview(m.data || m);
      setUnposted((u.data || u).items || []);
      setAlerts((a.data || a).items || []);
    } catch (e) {
      setErr(errorText(e));
    }
  };

  useEffect(() => {
    load();
  }, [month]);

  const syncAll = async () => {
    setBusy(true);
    setErr("");
    try {
      await api.post(`${prefix}/sync-unposted`, null, { params: { period: month } });
      await load();
    } catch (e) {
      setErr(errorText(e));
    } finally {
      setBusy(false);
    }
  };

  const exportCsv = async () => {
    setBusy(true);
    setErr("");
    try {
      const res = await api.get(`${prefix}/export.csv`, {
        params: { period: month },
        responseType: "blob",
      });
      const blob = new Blob([res.data || res], { type: "text/csv;charset=utf-8" });
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = `ipo-rd-labor-${month}.csv`;
      a.click();
      URL.revokeObjectURL(url);
    } catch (e) {
      setErr(errorText(e));
    } finally {
      setBusy(false);
    }
  };

  return (
    <>
      {err && <p className="tcrb-error">{err}</p>}
      {overview && (
        <div className="tcrb-stats">
          <div className="tcrb-stat">
            <span>合计工时</span>
            <strong>{overview.total_hours}</strong>
          </div>
          <div className="tcrb-stat">
            <span>合计人工费用</span>
            <strong>{money(overview.total_amount)}</strong>
          </div>
          <div className="tcrb-stat">
            <span>客户项目</span>
            <strong>{money(overview.project_amount)}</strong>
          </div>
          <div className="tcrb-stat">
            <span>研发课题</span>
            <strong>{money(overview.rd_amount)}</strong>
          </div>
        </div>
      )}
      <div className="tcrb-actions">
        <button type="button" className="tcrb-btn accent" disabled={busy} onClick={syncAll}>
          未入账一键同步
        </button>
        <button type="button" className="tcrb-btn" disabled={busy} onClick={exportCsv}>
          导出 IPO 研发人工底稿 CSV
        </button>
        <button type="button" className="tcrb-btn" disabled={busy} onClick={load}>
          刷新
        </button>
      </div>

      <section className="tcrb-section">
        <h2>月度工时分摊总览</h2>
        <p>按人员汇总客户项目与研发课题工时占比及费用。</p>
        {!overview?.people?.length ? (
          <p className="tcrb-empty">本月暂无已入账分摊明细</p>
        ) : (
          <Table head={["人员", "总工时", "客户占比", "研发占比", "客户费用", "研发费用"]}>
            {overview.people.map((p) => (
              <tr key={p.user_id}>
                <td>{p.user_name}</td>
                <td>{p.hours}</td>
                <td>{p.project_hour_pct}%</td>
                <td>{p.rd_hour_pct}%</td>
                <td>{money(p.project_amount)}</td>
                <td>{money(p.rd_amount)}</td>
              </tr>
            ))}
          </Table>
        )}
      </section>

      <section className="tcrb-section">
        <h2>未入账工时核对</h2>
        <p>已审批但尚未写入项目/研发台账的工时，可一键同步。</p>
        {!unposted.length ? (
          <p className="tcrb-empty">本月无未入账工时</p>
        ) : (
          <Table head={["工时单", "人员", "日期", "工时", "去向"]}>
            {unposted.map((r) => (
              <tr key={r.timesheet_id}>
                <td>#{r.timesheet_id}</td>
                <td>{r.user_name}</td>
                <td>{r.work_date}</td>
                <td>{r.hours}</td>
                <td>{r.destination === "RD" ? "研发课题" : "客户项目"}</td>
              </tr>
            ))}
          </Table>
        )}
      </section>

      <section className="tcrb-section">
        <h2>异常超工时预警</h2>
        <p>单人单日合计超 12 小时预警，超 24 小时硬违规。</p>
        {!alerts.length ? (
          <p className="tcrb-empty">本月无超工时预警</p>
        ) : (
          <Table head={["人员", "日期", "合计工时", "级别"]}>
            {alerts.map((r) => (
              <tr key={`${r.user_id}-${r.work_date}`}>
                <td>{r.user_name || r.user_id}</td>
                <td>{r.work_date}</td>
                <td className={r.level === "HARD" ? "tcrb-hard" : "tcrb-warn"}>{r.total_hours}</td>
                <td className={r.level === "HARD" ? "tcrb-hard" : "tcrb-warn"}>
                  {r.level === "HARD" ? "硬上限" : "预警"}
                </td>
              </tr>
            ))}
          </Table>
        )}
      </section>
    </>
  );
}
