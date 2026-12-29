import { useEffect, useState } from "react";
import { periodClosingApi } from "../../services/api/periodClosing";
import { usePermission } from "../../hooks/usePermission";
import "./period-closing.css";

const STATUS_LABEL = {
  OPEN: "开放",
  CLOSING_CHECK: "关账自检中",
  CLOSED: "已关账",
  REOPENED: "已反关账",
};

const currentMonth = () => {
  const d = new Date();
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}`;
};

const errText = (e) => {
  const v = e?.response?.data?.detail || e?.response?.data?.message;
  if (typeof v === "string") return v;
  if (v && typeof v === "object" && v.message) return v.message;
  return "请求失败，请稍后重试";
};

function downloadBlob(blob, filename) {
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = filename;
  a.click();
  URL.revokeObjectURL(url);
}

export default function PeriodClosingPage() {
  const { hasPermission, isLoading } = usePermission();
  const [period, setPeriod] = useState(currentMonth);
  const [info, setInfo] = useState(null);
  const [checklist, setChecklist] = useState(null);
  const [vouchers, setVouchers] = useState(null);
  const [logs, setLogs] = useState([]);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [closeOpen, setCloseOpen] = useState(false);
  const [reopenOpen, setReopenOpen] = useState(false);
  const [force, setForce] = useState(false);
  const [forceNote, setForceNote] = useState("");
  const [reopenReason, setReopenReason] = useState("");
  const [approverId, setApproverId] = useState("");

  const canRead = hasPermission("period_closing:read");
  const canClose = hasPermission("period_closing:close");
  const canReopen = hasPermission("period_closing:reopen");

  const refresh = async () => {
    setError("");
    try {
      let periodRes;
      try {
        periodRes = await periodClosingApi.getPeriod(period);
      } catch (e) {
        if (e?.response?.status === 404 && canClose) {
          periodRes = await periodClosingApi.createPeriod(period);
        } else {
          throw e;
        }
      }
      setInfo(periodRes.data);
      try {
        const cl = await periodClosingApi.getChecklist(period);
        setChecklist(cl.data);
      } catch {
        setChecklist(null);
      }
      try {
        const v = await periodClosingApi.previewVouchers(period);
        setVouchers(v.data);
      } catch {
        setVouchers(null);
      }
      const audit = await periodClosingApi.listAuditLogs(period, {
        page: 1,
        page_size: 20,
      });
      setLogs(audit.data.items || []);
    } catch (e) {
      setError(errText(e));
    }
  };

  useEffect(() => {
    if (isLoading || !canRead) return undefined;
    let cancelled = false;
    (async () => {
      setError("");
      try {
        let periodRes;
        try {
          periodRes = await periodClosingApi.getPeriod(period);
        } catch (e) {
          if (e?.response?.status === 404 && canClose) {
            periodRes = await periodClosingApi.createPeriod(period);
          } else {
            throw e;
          }
        }
        if (cancelled) return;
        setInfo(periodRes.data);
        try {
          const cl = await periodClosingApi.getChecklist(period);
          if (!cancelled) setChecklist(cl.data);
        } catch {
          if (!cancelled) setChecklist(null);
        }
        try {
          const v = await periodClosingApi.previewVouchers(period);
          if (!cancelled) setVouchers(v.data);
        } catch {
          if (!cancelled) setVouchers(null);
        }
        const audit = await periodClosingApi.listAuditLogs(period, {
          page: 1,
          page_size: 20,
        });
        if (!cancelled) setLogs(audit.data.items || []);
      } catch (e) {
        if (!cancelled) setError(errText(e));
      }
    })();
    return () => {
      cancelled = true;
    };
  }, [period, isLoading, canRead, canClose]);

  const run = async (fn) => {
    setBusy(true);
    setError("");
    try {
      await fn();
      await refresh();
    } catch (e) {
      setError(errText(e));
    } finally {
      setBusy(false);
    }
  };

  if (isLoading) return <p className="pc-muted">正在核对权限…</p>;
  if (!canRead) {
    return <p className="pc-muted">当前账号无财务关账查看权限。</p>;
  }

  return (
    <div className="pc">
      <header className="pc-header">
        <div>
          <h1>月度财务关账</h1>
          <p>
            会计期间硬锁、截止性自检、总账凭证导出（金蝶/用友）与 IPO
            截止性审计底稿。
          </p>
        </div>
        <label>
          会计期间
          <input
            type="month"
            min="2000-01"
            max="2099-12"
            value={period}
            onChange={(e) => setPeriod(e.target.value)}
          />
        </label>
      </header>

      {error ? <div className="pc-error">{error}</div> : null}

      <section className="pc-panel">
        <h2>期间状态看板</h2>
        <div className="pc-status-row">
          <span className={`pc-badge status-${info?.status || "OPEN"}`}>
            {STATUS_LABEL[info?.status] || info?.status || "未创建"}
          </span>
          <span>
            {info?.start_date} ~ {info?.end_date}
          </span>
          <span>版本 {info?.revision ?? "-"}</span>
        </div>
        <div className="pc-actions">
          {canClose ? (
            <button
              type="button"
              disabled={busy}
              onClick={() =>
                run(async () => {
                  const res = await periodClosingApi.runChecklist(period);
                  setChecklist(res.data);
                })
              }
            >
              运行截止性自检
            </button>
          ) : null}
          {canClose ? (
            <button type="button" disabled={busy} onClick={() => setCloseOpen(true)}>
              一键关账
            </button>
          ) : null}
          {canReopen ? (
            <button
              type="button"
              disabled={busy || info?.status !== "CLOSED"}
              onClick={() => setReopenOpen(true)}
            >
              反关账
            </button>
          ) : null}
          {canClose ? (
            <button
              type="button"
              disabled={busy}
              onClick={() =>
                run(async () => {
                  const res = await periodClosingApi.generateVouchers(period);
                  setVouchers(res.data);
                })
              }
            >
              生成总账凭证
            </button>
          ) : null}
          <button
            type="button"
            disabled={busy}
            onClick={() =>
              run(async () => {
                const res = await periodClosingApi.exportVouchers(period, "kingdee");
                downloadBlob(res.data, `vouchers_${period}_kingdee.csv`);
              })
            }
          >
            导出金蝶 CSV
          </button>
          <button
            type="button"
            disabled={busy}
            onClick={() =>
              run(async () => {
                const res = await periodClosingApi.exportVouchers(period, "yonyou");
                downloadBlob(res.data, `vouchers_${period}_yonyou.csv`);
              })
            }
          >
            导出用友 CSV
          </button>
          <button
            type="button"
            disabled={busy}
            onClick={() =>
              run(async () => {
                const res = await periodClosingApi.exportAuditWorkbook(period);
                downloadBlob(res.data, `ipo_cutoff_workbook_${period}.csv`);
              })
            }
          >
            IPO 审计底稿
          </button>
        </div>
      </section>

      <section className="pc-panel">
        <h2>关账前截止性自检清单</h2>
        {!checklist?.items?.length ? (
          <p className="pc-muted">尚未运行自检。</p>
        ) : (
          <>
            <p>
              阻断 {checklist.blocker_count} · 警告 {checklist.warning_count} ·{" "}
              {checklist.can_close ? "允许关账" : "存在阻断项"}
            </p>
            <table className="pc-table">
              <thead>
                <tr>
                  <th>类别</th>
                  <th>检查项</th>
                  <th>严重度</th>
                  <th>状态</th>
                  <th>数量</th>
                  <th>说明</th>
                </tr>
              </thead>
              <tbody>
                {checklist.items.map((item) => (
                  <tr key={item.id}>
                    <td>{item.category}</td>
                    <td>{item.title}</td>
                    <td>{item.severity}</td>
                    <td>{item.status}</td>
                    <td>{item.count}</td>
                    <td>{item.detail}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </>
        )}
      </section>

      <section className="pc-panel">
        <h2>总账凭证预览</h2>
        {!vouchers?.vouchers?.length ? (
          <p className="pc-muted">暂无凭证，请先生成。</p>
        ) : (
          <>
            <p>
              借贷{vouchers.balanced ? "平衡" : "不平衡"} · 借{" "}
              {Number(vouchers.total_debit).toFixed(2)} / 贷{" "}
              {Number(vouchers.total_credit).toFixed(2)}
            </p>
            {vouchers.vouchers.map((v) => (
              <div key={v.id} className="pc-voucher">
                <h3>
                  {v.voucher_no} · {v.summary}
                </h3>
                <table className="pc-table">
                  <thead>
                    <tr>
                      <th>科目</th>
                      <th>摘要</th>
                      <th>借方</th>
                      <th>贷方</th>
                      <th>项目</th>
                    </tr>
                  </thead>
                  <tbody>
                    {v.lines.map((ln) => (
                      <tr key={`${v.id}-${ln.line_no}`}>
                        <td>
                          {ln.account_code} {ln.account_name}
                        </td>
                        <td>{ln.summary}</td>
                        <td>{Number(ln.debit).toFixed(2)}</td>
                        <td>{Number(ln.credit).toFixed(2)}</td>
                        <td>{ln.project_code || "-"}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            ))}
          </>
        )}
      </section>

      <section className="pc-panel">
        <h2>审计操作日志</h2>
        {!logs.length ? (
          <p className="pc-muted">暂无日志。</p>
        ) : (
          <table className="pc-table">
            <thead>
              <tr>
                <th>动作</th>
                <th>状态变更</th>
                <th>原因</th>
                <th>审批人</th>
                <th>时间</th>
              </tr>
            </thead>
            <tbody>
              {logs.map((log) => (
                <tr key={log.id}>
                  <td>{log.action}</td>
                  <td>
                    {log.from_status || "-"} → {log.to_status || "-"}
                  </td>
                  <td>{log.reason}</td>
                  <td>{log.approver_id || "-"}</td>
                  <td>{log.created_at || "-"}</td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </section>

      {closeOpen ? (
        <div className="pc-modal">
          <div className="pc-modal-body">
            <h3>确认关账 {period}</h3>
            <label className="pc-check">
              <input
                type="checkbox"
                checked={force}
                onChange={(e) => setForce(e.target.checked)}
              />
              存在阻断项时强制特批关账
            </label>
            {force ? (
              <textarea
                placeholder="强制关账审批意见（必填）"
                value={forceNote}
                onChange={(e) => setForceNote(e.target.value)}
              />
            ) : null}
            <div className="pc-actions">
              <button type="button" onClick={() => setCloseOpen(false)}>
                取消
              </button>
              <button
                type="button"
                disabled={busy}
                onClick={() =>
                  run(async () => {
                    await periodClosingApi.close(period, {
                      force,
                      force_note: forceNote || null,
                    });
                    setCloseOpen(false);
                    setForce(false);
                    setForceNote("");
                  })
                }
              >
                确认关账
              </button>
            </div>
          </div>
        </div>
      ) : null}

      {reopenOpen ? (
        <div className="pc-modal">
          <div className="pc-modal-body">
            <h3>反关账审批 {period}</h3>
            <textarea
              placeholder="反关账原因（必填）"
              value={reopenReason}
              onChange={(e) => setReopenReason(e.target.value)}
            />
            <label>
              审批人用户 ID
              <input
                value={approverId}
                onChange={(e) => setApproverId(e.target.value)}
                placeholder="请输入审批人 ID"
              />
            </label>
            <div className="pc-actions">
              <button type="button" onClick={() => setReopenOpen(false)}>
                取消
              </button>
              <button
                type="button"
                disabled={busy}
                onClick={() =>
                  run(async () => {
                    await periodClosingApi.reopen(period, {
                      reason: reopenReason,
                      approver_id: Number(approverId),
                    });
                    setReopenOpen(false);
                    setReopenReason("");
                    setApproverId("");
                  })
                }
              >
                提交反关账
              </button>
            </div>
          </div>
        </div>
      ) : null}
    </div>
  );
}
