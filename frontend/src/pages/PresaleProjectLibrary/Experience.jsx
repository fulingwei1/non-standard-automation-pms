import { useState } from "react";
import { Field, Profile, causes, stages, initialProfile } from "./LineModel";
import { projectLibrary as api } from "../../services/projectLibrary";
import { uuid } from "./costRows";
import { money, explain } from "./shared";

const decisionLabel = {
  accept: "可用于报价",
  reject: "需修订",
  withdraw: "已停用",
};
const responsibles = {
  CLIENT: "客户",
  INTERNAL: "内部",
  VENDOR: "供应商",
  SHARED: "共同承担",
  OTHER: "其他",
};
function initial(data) {
  return {
    ...(data.submitted || {
      profile: data.profile || initialProfile(),
      incidents: [],
      baseline: data.baseline || "",
      no_incidents: "",
      exclusions: "",
      source_ref: "",
    }),
    basis: data.basis,
    verified: false,
  };
}

export default function Experience({ id, openInitially = false }) {
  const [data, show] = useState(null),
    [form, fill] = useState(null),
    [busy, lock] = useState(false),
    [error, fail] = useState(""),
    [notice, tell] = useState("");
  const [comment, explainReview] = useState(""),
    [checked, mark] = useState(false);
  async function load() {
    lock(true);
    fail("");
    try {
      const current = await api.sample(id);
      show(current);
      fill(initial(current));
      mark(false);
      explainReview("");
    } catch (e) {
      fail(explain(e));
      show(null);
    } finally {
      lock(false);
    }
  }
  const set = (patch) => {
    fill({ ...form, ...patch, verified: patch.verified ?? false });
    tell("");
    fail("");
  };
  async function run(decision) {
    if (busy) return;
    fail("");
    lock(true);
    tell("");
    try {
      if (decision)
        await api.verifySample(id, data.sample_id, {
          key: uuid(),
          decision,
          comment,
        });
      else await api.captureSample(id, form);
      await load();
      tell(
        decision
          ? "已记录本次复核。"
          : "样本已保存，须另一位授权人核对后才参与报价。",
      );
    } catch (e) {
      fail(explain(e));
    } finally {
      lock(false);
    }
  }
  function edit(i, patch) {
    set({
      incidents: form.incidents.map((r, j) =>
        i === j ? { ...r, ...patch } : r,
      ),
    });
  }
  const frozen = !!data?.baseline,
    approved = data?.review?.decision === "accept";
  const openReview =
    data?.can_review &&
    !data?.changed &&
    !data?.problems?.length &&
    !data?.review;
  const same =
    !!data?.submitted &&
    JSON.stringify({ ...form, verified: true }) ===
      JSON.stringify(data.submitted);
  const valid =
    !!form?.verified &&
    !data?.problems?.length &&
    form.source_ref.trim() &&
    Number(form.baseline) > 0 &&
    form.profile.family.trim() &&
    Number(form.profile.cycle_seconds) > 0 &&
    (form.incidents.length || form.no_incidents.trim().length >= 4);
  return (
    <details
      className="lm-box"
      open={openInitially || undefined}
      onToggle={(e) => {
        if (e.currentTarget.open && !data && !busy) load();
      }}
    >
      <summary>变更复盘与报价样本</summary>
      {error && (
        <p role="alert" className="pl-warn">
          {error}
        </p>
      )}
      {notice && (
        <p role="status" className="pl-accent">
          {notice}
        </p>
      )}
      {busy && <small>正在核对原单…</small>}
      {!busy && !data && error && (
        <button type="button" onClick={load}>
          重试
        </button>
      )}
      {data && (
        <>
          <div className="lm-head">
            <b>
              已归集实际 {money(data.actual)} · 工时{" "}
              {data.actual_hours == null
                ? "未取得"
                : Number(data.actual_hours) + " h"}
            </b>
            <button type="button" disabled={busy} onClick={load}>
              重新读取原单
            </button>
          </div>
          <p>
            工程变更 {data.clues.ecn} 张，已批变更费{" "}
            {data.clues.approved_ecn_costs} 笔，返工 {data.clues.rework}{" "}
            单，派工 {data.clues.dispatch} 单，问题 {data.clues.incidents}{" "}
            条。线索可能来自同一事件，请勿逐项相加。
          </p>
          {data.problems.map((v, i) => (
            <p key={i} className="pl-warn">
              {v}
            </p>
          ))}
          {data.sample_id && (
            <p>
              样本 #{data.sample_id} ·{" "}
              {data.changed
                ? "原始凭据已更新，已退出校准"
                : decisionLabel[data.review?.decision] || "待另一人复核"}
              {data.review?.comment}
            </p>
          )}
          {data.separate_ecn && (
            <p className="pl-warn">
              存在独立工程变更金额，请说明与领料、返工和工时凭证的排重依据。
            </p>
          )}
          {data.legacy_baseline && (
            <p>
              原报价成本 {money(data.legacy_baseline)}
              。请先剔除原来已计风险的部分，记录同口径依据。
            </p>
          )}
          {data.problems.length === 0 && (
            <>
              <fieldset disabled={!data.can_write || busy}>
                <Profile
                  value={form.profile}
                  onChange={(profile) => set({ profile })}
                  disabled={frozen}
                />
                <div className="lm-grid">
                  <Field
                    label="原报价基础成本（元）"
                    number
                    disabled={frozen}
                    value={form.baseline}
                    onChange={(v) => set({ baseline: v })}
                  />
                  <Field
                    label="报价及关账凭证"
                    limit={180}
                    value={form.source_ref}
                    onChange={(v) => set({ source_ref: v })}
                  />
                </div>
                <p>
                  实际支出已在项目成本内，下方只标记其中哪些属于意外增量。补偿单列作复盘，未自动抵减未来风险。
                </p>
                {form.incidents.map((e, i) => {
                  const field = (k, label, extra = {}) => (
                    <Field
                      label={label}
                      value={e[k]}
                      onChange={(v) => edit(i, { [k]: v })}
                      {...extra}
                    />
                  );
                  return (
                    <div className="lm-row" key={i}>
                      <div className="lm-head">
                        <b>风险事件 {i + 1}</b>
                        <button
                          type="button"
                          onClick={() =>
                            set({
                              incidents: form.incidents.filter(
                                (_, j) => j !== i,
                              ),
                            })
                          }
                        >
                          移除事件
                        </button>
                      </div>
                      <div className="lm-grid">
                        {field("code", "事件编号", { limit: 80 })}
                        {field("cause", "主要原因", { options: causes })}
                        {field("owner", "责任归属", { options: responsibles })}
                        {field("stage", "发现阶段", { options: stages })}
                        {field("delay_days", "延期天数", { integer: true })}
                        {field("extra_hours", "额外工时", { number: true })}
                        {field("travel_days", "额外驻场人天", {
                          integer: true,
                        })}
                      </div>
                      {data.ecn.map((a) => (
                        <label key={a.id} className="lm-check">
                          <input
                            type="checkbox"
                            checked={e.ecn_ids.includes(a.id)}
                            onChange={(v) =>
                              edit(i, {
                                ecn_ids: v.target.checked
                                  ? [...e.ecn_ids, a.id]
                                  : e.ecn_ids.filter((n) => n !== a.id),
                              })
                            }
                          />
                          {a.code} · 预估 {money(a.estimate)} · 计划影响{" "}
                          {a.impact_days ?? "待核"} 天
                        </label>
                      ))}
                      {field("issue", "事情经过与根因", {
                        limit: 400,
                        multiline: true,
                      })}
                      {field("lesson", "下次估价或合同如何处理", {
                        limit: 400,
                        multiline: true,
                      })}
                      {field("evidence", "原始变更或返工凭据", { limit: 200 })}
                      {e.costs.map((r, j) => {
                        const update = (v) =>
                          edit(i, {
                            costs: e.costs.map((c, h) =>
                              h === j ? { ...c, ...v } : c,
                            ),
                          });
                        return (
                          <div key={j} className="lm-actions">
                            <Field
                              label="项目成本原单"
                              value={r.cost_id}
                              options={Object.fromEntries([
                                ["", "选择原单"],
                                ...data.costs
                                  .filter((c) => Number(c.amount) > 0)
                                  .map((c) => [
                                    c.id,
                                    "#" +
                                      c.id +
                                      " " +
                                      c.date +
                                      " " +
                                      c.kind +
                                      " " +
                                      money(c.amount),
                                  ]),
                              ])}
                              onChange={(v) => update({ cost_id: Number(v) })}
                            />
                            <Field
                              label="其中增量（元）"
                              number
                              value={r.amount}
                              onChange={(v) => update({ amount: v })}
                            />
                            <button
                              type="button"
                              onClick={() =>
                                edit(i, {
                                  costs: e.costs.filter((_, h) => j !== h),
                                })
                              }
                            >
                              移除原单
                            </button>
                          </div>
                        );
                      })}
                      {!e.costs.length &&
                        field("no_cost_reason", "无直接增量的核实依据", {
                          limit: 250,
                        })}
                      <button
                        type="button"
                        onClick={() =>
                          edit(i, {
                            costs: [...e.costs, { cost_id: "", amount: "" }],
                          })
                        }
                      >
                        关联实际成本
                      </button>
                      <div className="lm-grid">
                        {field("recovery", "已确认补偿（元）", {
                          number: true,
                        })}
                        {field("recovery_evidence", "签价或索赔凭证", {
                          limit: 150,
                        })}
                      </div>
                    </div>
                  );
                })}
                <button
                  type="button"
                  disabled={form.incidents.length >= 100}
                  onClick={() =>
                    set({
                      no_incidents: "",
                      incidents: [
                        ...form.incidents,
                        {
                          code: "",
                          cause: "CUSTOMER",
                          owner: "CLIENT",
                          stage: "DESIGN",
                          delay_days: 0,
                          extra_hours: "0",
                          travel_days: 0,
                          issue: "",
                          evidence: "",
                          lesson: "",
                          ecn_ids: [],
                          costs: [],
                          no_cost_reason: "",
                          recovery: "0",
                          recovery_evidence: "",
                        },
                      ],
                    })
                  }
                >
                  增加一次变更或意外
                </button>
                {!form.incidents.length && (
                  <Field
                    label="核实未发生意外的依据"
                    value={form.no_incidents}
                    limit={300}
                    onChange={(v) => set({ no_incidents: v })}
                    placeholder="明确查过哪些记录，不能将空白当作零发生"
                  />
                )}
                <Field
                  label="合并、排除及原报价风险剔除依据"
                  value={form.exclusions}
                  limit={500}
                  onChange={(v) => set({ exclusions: v })}
                  multiline
                />
                {data.can_write && (
                  <>
                    <label className="lm-check">
                      <input
                        type="checkbox"
                        checked={form.verified}
                        onChange={(e) => set({ verified: e.target.checked })}
                      />
                      已核实同一范围、原始估算、成本及事件，且信息已脱敏
                    </label>
                    <button
                      className="pl-primary"
                      type="button"
                      disabled={!valid || busy}
                      onClick={() => run(null)}
                    >
                      保存待核样本
                    </button>
                  </>
                )}
              </fieldset>
              {(openReview || (data.can_review && approved)) && (
                <>
                  <Field
                    label="样本复核意见"
                    value={comment}
                    limit={250}
                    onChange={explainReview}
                  />
                  <label className="lm-check">
                    <input
                      type="checkbox"
                      checked={checked}
                      onChange={(e) => mark(e.target.checked)}
                    />
                    已核实所示原单和金额，按已保存版本办理
                  </label>
                  <div className="lm-actions">
                    {(approved ? ["withdraw"] : ["accept", "reject"]).map(
                      (key) => (
                        <button
                          type="button"
                          key={key}
                          disabled={
                            busy ||
                            !checked ||
                            !same ||
                            comment.trim().length < 3
                          }
                          onClick={() => run(key)}
                        >
                          {
                            {
                              accept: "核实并用于后续报价",
                              reject: "退回修订",
                              withdraw: "停用该样本",
                            }[key]
                          }
                        </button>
                      ),
                    )}
                  </div>
                  {!same && (
                    <small>页面有未保存更改，请先重新读取原单再复核。</small>
                  )}
                </>
              )}
            </>
          )}
        </>
      )}
    </details>
  );
}
