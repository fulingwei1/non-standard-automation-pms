import { useEffect, useRef, useState } from "react";
import { api } from "../../services/api/client";
import { usePermission } from "../../hooks/usePermission";
import { kinds } from "../Timesheet/hours";
import { uuid } from "../PresaleProjectLibrary/costRows";
import "./payroll.css";

const prefix = "/payroll-cost";
const state = {
  OPEN: "待导入",
  DRAFT: "待核对",
  REVIEW: "待财务复核",
  RETURNED: "已退回",
  CLOSED: "已关账",
  REVERSING: "待复核冲销",
  REVERSED: "已冲销",
};
const actions = {
  stage: "导入核对",
  submit: "提交财务复核",
  withdraw: "撤回申请",
  approve: "复核通过并关账",
  reject: "退回制单",
  request_reversal: "申请冲销",
  reverse: "确认冲销",
  reject_reversal: "驳回冲销",
};
const currentMonth = () => {
  const d = new Date();
  return d.getFullYear() + "-" + String(d.getMonth() + 1).padStart(2, "0");
};
const money = (cent) =>
  cent == null
    ? "待核"
    : "¥" +
      (Number(cent) / 100).toLocaleString("zh-CN", {
        minimumFractionDigits: 2,
        maximumFractionDigits: 2,
      });
const errorText = (e) => {
  const v = e.response?.data?.message || e.response?.data?.detail;
  return typeof v === "string" ? v : "请求未完成，请刷新核对当前版本。";
};
const add = (rows, key) => rows.reduce((a, b) => a + b[key], 0);
const disabledReason =
  "当前账号不能查看薪资明细。请由同时具有敏感人事和财务核算权限的经办人操作。";
function Table({ head, children }) {
  return (
    <div className="lc-scroll" tabIndex={0}>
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
function Action({ children, disabled, onClick, accent = "", type = "button" }) {
  return (
    <button
      type={type}
      className={"lc-btn " + accent}
      disabled={disabled}
      onClick={onClick}
    >
      {children}
    </button>
  );
}

export default function PayrollCost() {
  const { hasPermission, hasAnyPermission, isLoading } = usePermission();
  const [month, setMonth] = useState(currentMonth);
  const [ver, select] = useState("");
  if (isLoading) return <p>正在核对权限…</p>;
  if (
    !hasPermission("hr:read_sensitive") ||
    !hasAnyPermission(["cost:manage", "finance:report:read"])
  )
    return <p>{disabledReason}</p>;
  return (
    <div className="lc">
      <div className="lc-header">
        <div>
          <h1>人工月结</h1>
          <p>工资、日考勤和已审批工时逐人核对。项目与研发只接收核定汇总。</p>
        </div>
        <label>
          核算月份
          <input
            type="month"
            min="2000-01"
            max="2099-12"
            value={month}
            onChange={(e) => {
              setMonth(e.target.value);
              select("");
            }}
          />
        </label>
      </div>
      {month && (
        <Workspace
          key={month + "-" + ver}
          month={month}
          version={ver}
          select={select}
        />
      )}
    </div>
  );
}
function Workspace({ month, version, select }) {
  const [data, setData] = useState(null),
    [err, fail] = useState(""),
    [busy, setBusy] = useState(false),
    [msg, tell] = useState("");
  const request = useRef(0),
    lock = useRef(false),
    last = useRef(null);
  const load = async () => {
    const n = ++request.current;
    try {
      const r = await api.get(prefix + "/" + month, {
        params: version ? { version } : {},
      });
      if (request.current === n) setData(r.data);
    } catch (e) {
      if (request.current === n) {
        setData(null);
        fail(errorText(e));
      }
    }
  };
  useEffect(() => {
    load();
    return () => {
      request.current++;
    };
  }, [month, version]);
  const job = data?.current,
    can = data?.permissions;
  const execute = async (action, fields, form = false) => {
    if (lock.current || !data) return;
    lock.current = true;
    setBusy(true);
    fail("");
    tell("");
    const desc = form
      ? [...fields.entries()].map(([k, v]) => [
          k,
          v instanceof File ? [v.name, v.size, v.lastModified] : v,
        ])
      : fields;
    const tag = JSON.stringify([month, action, data.revision, desc]);
    if (last.current?.tag !== tag) last.current = { tag, key: uuid() };
    try {
      const base = prefix + "/" + month;
      if (form) {
        fields.set("request_id", last.current.key);
        fields.set("revision", String(data.revision));
        await api.post(base + "/import", fields, {
          headers: { "Content-Type": "multipart/form-data" },
          timeout: 120000,
        });
      } else
        await api.post(
          base + "/actions",
          {
            ...fields,
            action,
            revision: data.revision,
            request_id: last.current.key,
          },
          { timeout: 120000 },
        );
      last.current = null;
      tell(actions[action] + "已完成");
      await load();
    } catch (e) {
      fail(errorText(e));
      if ([401, 403, 409].includes(e.response?.status)) await load();
    } finally {
      lock.current = false;
      setBusy(false);
    }
  };
  async function download(path, name) {
    fail("");
    try {
      const r = await api.get(prefix + path, { responseType: "blob" });
      const link = document.createElement("a"),
        url = URL.createObjectURL(r.data);
      link.href = url;
      link.download = name + ".csv";
      link.click();
      setTimeout(() => URL.revokeObjectURL(url), 10000);
    } catch {
      fail("下载未完成，请重新核对权限和版本。");
    }
  }
  return (
    <>
      <div className="lc-header">
        <div className="lc-tools">
          {data && (
            <>
              <b>
                {data.company} · {month}
              </b>
              <span className="lc-flag">
                {state[job?.status || data.status]}
              </span>
              {job && (
                <label>
                  核算版本
                  <select
                    disabled={busy}
                    value={version}
                    onChange={(e) => select(e.target.value)}
                  >
                    <option value="">当前版本</option>
                    {data.versions.map((r) => (
                      <option value={r.version} key={r.version}>
                        V{r.version} {state[r.status]}
                      </option>
                    ))}
                  </select>
                </label>
              )}
            </>
          )}
        </div>
        <div className="lc-tools">
          <Action
            disabled={busy}
            onClick={() => {
              fail("");
              setData(null);
              load();
            }}
          >
            刷新
          </Action>
          {job && (
            <Action
              onClick={() =>
                download(
                  "/" + month + "/export?version=" + job.version,
                  "人工核对-" + month + "-V" + job.version,
                )
              }
            >
              导出核对明细
            </Action>
          )}
        </div>
      </div>
      {err && <div role="alert">{err}</div>}
      {msg && <p role="status">{msg}</p>}
      {!data && !err && <p>正在加载本月记录…</p>}
      {data && !data.protected && (
        <div role="alert">
          服务器尚未配置持久化加密密钥，不能保存薪资。请由系统管理员按部署说明配置。
        </div>
      )}
      {data && (
        <Check
          key={data.revision + "check"}
          data={data}
          month={month}
          download={download}
        />
      )}
      {job && (
        <Review
          key={data.revision + ":" + job.version}
          job={job}
          can={can}
          busy={busy}
          execute={execute}
        />
      )}
      {can?.prepare &&
        (!job || (job.is_latest && !version)) &&
        ["DRAFT", "OPEN", "RETURNED", "REVERSED"].includes(data.status) && (
          <Upload
            key={data.revision}
            month={month}
            data={data}
            execute={execute}
            download={download}
            busy={busy}
          />
        )}
      {data && !job && !can.prepare && (
        <div className="lc-panel">当月没有待复核的人工核算单。</div>
      )}
      {!!data?.events?.length && (
        <section className="lc-panel">
          <h2>操作与复核记录</h2>
          <div>
            {data.events.map((e) => (
              <div className="lc-event" key={e.revision}>
                <div className="lc-pair">
                  <b>
                    {actions[e.action]} · 批次 #{e.run_id}
                  </b>
                  <small>
                    流水 {e.revision} 账号 #{e.actor}{" "}
                    {e.at?.replace("T", " ").slice(0, 19)}
                  </small>
                </div>
                <p>{e.note}</p>
              </div>
            ))}
          </div>
        </section>
      )}
    </>
  );
}
function Check({ data, month, download }) {
  const [report, show] = useState(null),
    [error, fail] = useState(""),
    [audit, history] = useState(null);
  useEffect(() => {
    let open = true;
    api
      .get(prefix + "/" + month + "/readiness")
      .then((r) => {
        if (open) show(r.data);
      })
      .catch((e) => {
        if (open) fail(errorText(e));
      });
    return () => {
      open = false;
    };
  }, [month]);
  const logs = async () => {
    try {
      const res = await api.get(prefix + "/" + month + "/access", {
        params: { page_size: 50 },
      });
      history(res.data.items);
    } catch (e) {
      fail(errorText(e));
    }
  };
  const purposes = {
    EXPORT: "导出核对明细",
    VIEW: "查看工资版本",
    HOURS: "下载报工原单",
    CHECK: "查看报工统计",
    RELEASE: "下载核定工资",
  };
  return (
    <section className="lc-panel">
      <div className="lc-header">
        <h2>工时原单核对</h2>
        <div className="lc-tools">
          <Action
            onClick={() =>
              download("/" + month + "/sources", "报工原单-" + month)
            }
          >
            导出报工原单
          </Action>
          {data.bridge && (
            <Action
              onClick={() =>
                download("/" + month + "/release", "工资系统控制数-" + month)
              }
            >
              下载已确认工资控制数
            </Action>
          )}
          {data.permissions.review && (
            <Action onClick={logs}>查看访问记录</Action>
          )}
        </div>
      </div>
      {error && <div role="alert">{error}</div>}
      {report && (
        <>
          <p>
            有报工的员工 {report.staff} 人，原单 {report.timesheets} 条，已审批{" "}
            {report.approved} 条，其中研发 {report.rd}{" "}
            条。未报工人员须以工资名册另行核对。
          </p>
          <div className="lc-tools">
            {[
              ["缺工号人数", "missing_employee"],
              ["未批工时单", "pending"],
              ["缺类型", "missing_type"],
              ["无归属", "missing_destination"],
              ["审批依据异常", "missing_approval"],
              ["缺工作内容", "missing_evidence"],
            ].map(([title, k]) => (
              <span key={k} className={report[k] ? "lc-diff" : ""}>
                {title} {report[k]}
              </span>
            ))}
          </div>
        </>
      )}
      {audit && (
        <details open>
          <summary>最近 50 次查看与下载</summary>
          <Table head={["时间", "账号", "操作", "批次"]}>
            {audit.map((v) => (
              <tr key={v.id}>
                <td>{v.at.replace("T", " ").slice(0, 19)}</td>
                <td>#{v.actor}</td>
                <td>{purposes[v.purpose]}</td>
                <td>{v.run_id || "—"}</td>
              </tr>
            ))}
          </Table>
        </details>
      )}
    </section>
  );
}
function Upload({ data, month, execute, download, busy }) {
  const [verified, agree] = useState(false);
  const [useRelease, source] = useState(data.bridge);
  const [count, setCount] = useState(""),
    [amount, setAmount] = useState("");
  const [ref, setRef] = useState("");
  const submit = (e) => {
    e.preventDefault();
    const form = new FormData(e.currentTarget);
    if (!form.get("direct")?.name) form.delete("direct");
    form.set("verified", String(verified));
    form.set("use_release", String(useRelease));
    execute("stage", form, true);
  };
  return (
    <section className="lc-panel">
      <div className="lc-header">
        <h2>{data.current ? "导入更正版本" : "导入本月工资和考勤"}</h2>
        <div className="lc-tools">
          <Action onClick={() => download("/template/payroll", "人工薪酬模板")}>
            工资模板
          </Action>
          <Action
            onClick={() => download("/template/attendance", "日考勤模板")}
          >
            考勤模板
          </Action>
          <Action onClick={() => download("/template/direct", "加班直归模板")}>
            加班直归模板
          </Action>
        </div>
      </div>
      <p>
        按工号匹配本公司员工，姓名不参与匹配。UTF-8 CSV，每份最多 16
        MB。提交只建立核对版本，不写入正式成本。
      </p>
      <form className="lc-controls" onSubmit={submit}>
        <label>
          工资来源
          <select
            value={useRelease ? "release" : "file"}
            onChange={(e) => source(e.target.value === "release")}
          >
            {data.allow_file && <option value="file">财务已核定文件</option>}
            {data.bridge && (
              <option value="release">薪资系统已确认版＋核定明细</option>
            )}
          </select>
        </label>
        <label>
          申报人数
          <input
            required
            name="staff_count"
            type="number"
            min="1"
            max="10000"
            value={count}
            onChange={(e) => setCount(e.target.value)}
          />
        </label>
        <label>
          应分配总额（元）
          <input
            required
            name="control_total"
            type="number"
            min="0"
            step="0.01"
            value={amount}
            onChange={(e) => setAmount(e.target.value)}
          />
        </label>
        <label>
          来源批次与凭证号
          <input
            required
            minLength={2}
            maxLength={150}
            name="source_ref"
            placeholder="工资批次号 / 审核编号"
            value={ref}
            onChange={(e) => setRef(e.target.value)}
          />
        </label>
        <label>
          工资核定明细
          <input required type="file" name="payroll" accept=".csv" />
        </label>
        <label>
          每日考勤及加班
          <input required type="file" name="attendance" accept=".csv" />
        </label>
        <label>
          按工时单核定加班费（选填）
          <input type="file" name="direct" accept=".csv" />
        </label>
        <details className="lc-wide">
          <summary>如何填报和核对</summary>
          <p>
            工资明细按人、按实际生效区间一行。正常应计、单位承担和三类加班合计须等于应分配总额。使用全额口径时正常应计不含加班，使用增量口径时已含加班小时的基础部分。已确认工资库比对仅支持全额，按员工逐项核对。
          </p>
          <p>
            考勤表按工号、日期、类型各一行，小时最多两位小数。支持正常、工作日加班、休息日加班、节假日加班、转调休和带薪假期。同人当月调薪或入离职请分段。同一工资段内的同类加班若费率一致，按对应工时比例分到各任务。
          </p>
          <p>
            有单独的加班金额或费率不同时，先下载报工原单，按工时单 ID
            填加班直归模板。同一工号、同一区间、同类加班有直归时，须列全该组每一笔，合计等于工资对应分项。直归金额不再追加分摊。
          </p>
        </details>
        <label className="lc-wide lc-check">
          <input
            type="checkbox"
            checked={verified}
            onChange={(e) => agree(e.target.checked)}
          />
          已核对 {month} 全员名册、工资分项、加班依据、考勤和总额
        </label>
        <div className="lc-wide">
          <Action
            type="submit"
            accent="lc-primary"
            disabled={!verified || busy || !data.protected}
          >
            {busy ? "核算中…" : "生成核对版本"}
          </Action>
        </div>
      </form>
    </section>
  );
}
function Review({ job, can, busy, execute }) {
  const [person, set] = useState(""),
    [code, pick] = useState(""),
    [note, input] = useState(""),
    [agree, verify] = useState(false);
  const [reviewers, list] = useState([]),
    [reviewer, choose] = useState(""),
    [query, search] = useState(""),
    [lookup, problem] = useState("");
  const stage = job.status;
  const own = can.prepare && job.mine;
  const actionable = job.is_latest;
  const actionsHere = [];
  if (actionable && stage === "DRAFT" && own && !job.issues.length)
    actionsHere.push("submit");
  if (actionable && stage === "CLOSED" && can.prepare)
    actionsHere.push("request_reversal");
  if (actionable && job.can_withdraw && ["REVIEW", "REVERSING"].includes(stage))
    actionsHere.push("withdraw");
  if (actionable && stage === "REVIEW" && job.assigned && can.review)
    actionsHere.push("approve", "reject");
  if (actionable && stage === "REVERSING" && job.assigned && can.review)
    actionsHere.push("reverse", "reject_reversal");
  const assign =
    actionsHere.includes("submit") || actionsHere.includes("request_reversal");
  useEffect(() => {
    if (!assign) return;
    let ok = true;
    const timer = setTimeout(
      () =>
        api
          .get(prefix + "/reviewers", {
            params: { keyword: query, page_size: 50 },
          })
          .then((r) => {
            if (ok) {
              list(r.data.items);
              problem("");
            }
          })
          .catch(() => {
            if (ok) problem("复核人读取失败");
          }),
      180,
    );
    return () => {
      ok = false;
      clearTimeout(timer);
    };
  }, [query, assign]);
  const filtered = job.lines.filter(
    (t) =>
      (!person || t.employee_no === person) &&
      (!code || t.destination === code),
  );
  const totals = job.totals,
    rd = totals.filter((t) => t.code.startsWith("R:")),
    projects = totals.filter((t) => t.code.startsWith("P:"));
  const categories = Object.fromEntries(totals.map((t) => [t.code, t.name]));
  return (
    <>
      <div className="lc-header">
        <p>
          版本 V{job.version} ·{" "}
          {job.source === "RELEASE" ? "薪资系统核对" : "财务文件"}
          {job.release && " V" + job.release.version} · {job.source_ref} · 制单
          #{job.maker} {job.approval_id ? "审批 #" + job.approval_id : ""}
        </p>
        <small>指纹 {job.snapshot.slice(0, 14)}</small>
      </div>
      <div className="lc-cards lc-pay-cards">
        <div>
          <span>应分配 · {job.staff_count} 人</span>
          <b>{money(add(job.people, "pay"))}</b>
        </div>
        <div>
          <span>交付人工</span>
          <b>{money(add(projects, "amount"))}</b>
        </div>
        <div>
          <span>研发人工</span>
          <b>{money(add(rd, "amount"))}</b>
        </div>
        <div>
          <span>间接及其他</span>
          <b>
            {money(
              add(totals, "amount") -
                add(projects, "amount") -
                add(rd, "amount"),
            )}
          </b>
        </div>
        <div>
          <span>与工资控制数差额</span>
          <b>{money(add(job.people, "difference"))}</b>
        </div>
      </div>
      {job.issues.length ? (
        <div role="alert">
          <b>有 {job.issues.length} 条待核事项，不能送审</b>
          <ul>
            {job.issues.map((v, i) => (
              <li key={i}>{v}</li>
            ))}
          </ul>
        </div>
      ) : (
        <p role="status">
          {stage === "REVERSED"
            ? "该版本已冲销，表中保留原始核算金额。"
            : "人数、各类工时及分摊金额已对平。请同时核对工作内容和研发依据。"}
        </p>
      )}
      <section className="lc-panel">
        <h2>逐人核对</h2>
        <Table
          head={[
            "工号与区间",
            "工时",
            "正常应计",
            "单位承担",
            "工作日加班",
            "休息日加班",
            "节假日加班",
            "应分配",
            "已分配",
            "差额",
          ]}
        >
          {job.people.map((p) => (
            <tr
              key={p.employee_no + p.start}
              className={person === p.employee_no ? "active" : ""}
            >
              <td>
                <button onClick={() => set(p.employee_no)}>
                  {p.employee_no}
                </button>
                <small>
                  {p.start} 至 {p.end}
                </small>
                <small>
                  {p.mode === "FULL" ? "全额" : "增量"} · {p.evidence}
                </small>
                {p.note && <small>{p.note}</small>}
              </td>
              <td>{p.hours / 100}</td>
              {[
                "normal",
                "employer",
                "overtime",
                "weekend",
                "holiday",
                "pay",
                "allocated",
                "difference",
              ].map((key) => (
                <td
                  className={
                    p.difference && key === "difference" ? "lc-diff" : "lc-cash"
                  }
                  key={key}
                >
                  {money(p[key])}
                </td>
              ))}
            </tr>
          ))}
        </Table>
        <h2>按成本去向汇总</h2>
        <Table
          head={[
            "项目或费用类别",
            "工时",
            "正常应计",
            "单位承担",
            "加班费",
            "合计",
          ]}
        >
          {totals.map((t) => (
            <tr key={t.code}>
              <td>
                <button onClick={() => pick(t.code)}>{t.name}</button>
                <small>
                  {t.code.startsWith("R:")
                    ? "研发"
                    : t.code.startsWith("P:")
                      ? "交付"
                      : "其他费用"}
                </small>
              </td>
              <td>{t.hours / 100}</td>
              {["normal", "employer", "extra", "amount"].map((k) => (
                <td key={k}>{money(t[k])}</td>
              ))}
            </tr>
          ))}
        </Table>
        <div className="lc-tools">
          <label>
            筛选工号
            <select value={person} onChange={(e) => set(e.target.value)}>
              <option value="">全部人员</option>
              {[...new Set(job.people.map((r) => r.employee_no))].map((v) => (
                <option key={v}>{v}</option>
              ))}
            </select>
          </label>
          <label>
            筛选去向
            <select value={code} onChange={(e) => pick(e.target.value)}>
              <option value="">全部去向</option>
              {totals.map((t) => (
                <option key={t.code} value={t.code}>
                  {t.name}
                </option>
              ))}
            </select>
          </label>
          <span>
            {filtered.length} 条 · {add(filtered, "hours") / 100} 小时 ·{" "}
            {money(add(filtered, "amount"))}
          </span>
        </div>
        <details key={person + code} open={!!(person || code)}>
          <summary>查看逐笔工时、审批与分摊依据</summary>
          <Table
            head={[
              "原单",
              "日期",
              "工号",
              "去向与工作内容",
              "类型",
              "小时",
              "正常",
              "单位承担",
              "加班",
              "合计",
              "考勤依据",
              "审批人",
            ]}
          >
            {filtered.map((l) => (
              <tr key={l.id}>
                <td>#{l.id}</td>
                <td>
                  {l.date}
                  <small>{l.start_at && l.start_at + " 至 " + l.end_at}</small>
                </td>
                <td>{l.employee_no}</td>
                <td>
                  {categories[l.destination] || "待核"}
                  <small>{l.evidence}</small>
                  {l.work_order_id && <small>工单 #{l.work_order_id}</small>}
                  <small>{l.reference}</small>
                </td>
                <td>{kinds[l.kind]}</td>
                <td>{l.hours / 100}</td>
                {["base", "employer", "extra", "amount"].map((k) => (
                  <td key={k}>{money(l[k])}</td>
                ))}
                <td>
                  {l.attendance || "待核"}
                  {l.direct_ref && <small>直归 · {l.direct_ref}</small>}
                </td>
                <td>
                  #{l.approver}
                  <small>{l.approved}</small>
                </td>
              </tr>
            ))}
          </Table>
        </details>
        {!!job.entries.length && (
          <details>
            <summary>核算分录与冲销记录</summary>
            <Table
              head={["分录", "动作", "归属", "金额", "业务记录", "原分录"]}
            >
              {job.entries.map((e) => (
                <tr key={e.id}>
                  <td>#{e.id}</td>
                  <td>{e.kind === "CLOSE" ? "关账" : "冲销"}</td>
                  <td>{categories[e.code]}</td>
                  <td>{money(Number(e.amount) * 100)}</td>
                  <td>
                    {e.rd_cost_id
                      ? "研发 #" + e.rd_cost_id
                      : e.project_cost_id
                        ? "项目 #" + e.project_cost_id
                        : "其他"}
                  </td>
                  <td>{e.original || "—"}</td>
                </tr>
              ))}
            </Table>
          </details>
        )}
      </section>
      {!!actionsHere.length && (
        <section className="lc-panel">
          <h2>独立财务复核</h2>
          {assign && (
            <div className="lc-tools">
              <label>
                检索复核人
                <input
                  value={query}
                  onChange={(e) => {
                    search(e.target.value);
                    choose("");
                  }}
                  maxLength={50}
                />
              </label>
              <label>
                指定复核人
                <select
                  value={reviewer}
                  onChange={(e) => choose(e.target.value)}
                >
                  <option value="">
                    {reviewers.length ? "请选择办理人" : "没有匹配的办理人"}
                  </option>
                  {reviewers.map((p) => (
                    <option key={p.id} value={p.id}>
                      {p.name} · {p.department || "未设部门"} #{p.id}
                    </option>
                  ))}
                </select>
              </label>
              {lookup && <p role="alert">{lookup}</p>}
            </div>
          )}
          <label>
            复核意见或操作原因
            <textarea
              maxLength={500}
              rows={2}
              value={note}
              onChange={(e) => input(e.target.value)}
              placeholder="请填写凭证或复核结论，避免写入个人薪酬信息"
            />
          </label>
          <label className="lc-check">
            <input
              type="checkbox"
              checked={agree}
              onChange={(e) => verify(e.target.checked)}
            />
            已核对当前版本和操作影响，确认本次处理
          </label>
          <div className="lc-tools">
            {actionsHere.map((a) => (
              <Action
                disabled={
                  busy ||
                  !agree ||
                  note.trim().length < 2 ||
                  (assign && !reviewer)
                }
                key={a}
                accent={
                  ["approve", "submit"].includes(a) ? "lc-primary" : "lc-danger"
                }
                onClick={() =>
                  execute(a, {
                    note,
                    ...(assign ? { reviewer_id: Number(reviewer) } : {}),
                  })
                }
              >
                {actions[a]}
              </Action>
            ))}
          </div>
        </section>
      )}
    </>
  );
}
