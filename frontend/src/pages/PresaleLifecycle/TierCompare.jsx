import { useState } from "react";
import { lifecycle as api } from "../../services/presaleLifecycle";
import { money, tierLabel, explain } from "../PresaleProjectLibrary/shared";
import { Confirm } from "./common";

const CLONE_TARGETS = ["basic", "standard", "premium"];

export function TierCompare({ flow, run }) {
  const tiers = flow.data?.config_tiers?.tiers || [];
  const selected = flow.data?.config_tiers?.selected_tier || flow.data?.selected_tier;
  const canManage =
    flow.permissions?.owner &&
    flow.permissions?.price &&
    flow.permissions?.cost &&
    ["COSTED", "PLANNED"].includes(flow.status);
  const canSelect =
    canManage &&
    ["COSTED", "ENGINEERED", "QUOTED", "QUOTE_REVIEW", "CONTRACT", "CONTRACT_REVIEW", "SIGNED"].includes(
      flow.status,
    );
  const [verified, setVerified] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const existing = new Set(tiers.map((t) => t.tier_code));
  const primary =
    tiers.find((t) => t.is_primary)?.tier_code ||
    tiers.find((t) => t.tier_code === "standard")?.tier_code ||
    tiers[0]?.tier_code;

  if (!tiers.length && flow.status !== "COSTED") return null;

  async function exportPdf(includeMargin) {
    setBusy(true);
    setError("");
    try {
      await api.comparisonPdf(flow.ticket.id, {
        revision: flow.revision,
        include_margin: includeMargin,
      });
    } catch (e) {
      setError(
        e?.response?.status === 409
          ? "工单有更新，请先刷新再导出。"
          : explain(e) || "导出对比 PDF 失败，请检查权限。",
      );
    } finally {
      setBusy(false);
    }
  }

  return (
    <section className="pl-card sl-tier-compare">
      <div className="pl-row pl-between">
        <h2>多档配置方案对比</h2>
        <small>最多 3 档 · 签约交接仅使用选定档</small>
      </div>
      {!tiers.length ? (
        <p className="sl-note">保存核价后，可在此派生降本版 / 高配版并并排对比。</p>
      ) : (
        <div className="sl-tier-grid">
          {tiers.map((tier) => (
            <article
              key={tier.tier_code}
              className={
                "sl-tier-card" +
                (tier.is_selected || selected === tier.tier_code
                  ? " is-selected"
                  : "")
              }
            >
              <header className="pl-row pl-between">
                <b>{tier.tier_label || tierLabel[tier.tier_code]}</b>
                <span className="sl-status">
                  {tier.is_primary ? "主档" : ""}
                  {tier.is_selected || selected === tier.tier_code
                    ? " · 签约档"
                    : ""}
                </span>
              </header>
              <p className="sl-tier-price">{money(tier.total)}</p>
              <small>
                未税 {money(tier.subtotal)} · 交期 {tier.lead_days || "—"} 天 ·{" "}
                {tier.item_count || 0} 项
              </small>
              {tier.gross_margin != null && (
                <small>毛利率 {Number(tier.gross_margin).toFixed(2)}%</small>
              )}
              {tier.config_diff && <p>差异：{tier.config_diff}</p>}
              {tier.highlights && <p>亮点：{tier.highlights}</p>}
              <div className="sl-actions">
                {canManage && (
                  <button
                    disabled={busy}
                    onClick={() => run("activate-tier", { tier: tier.tier_code })}
                  >
                    编辑此档
                  </button>
                )}
                {canSelect && (
                  <button
                    className="pl-primary"
                    disabled={busy || !verified || tier.is_selected}
                    onClick={() =>
                      run("select-tier", {
                        tier: tier.tier_code,
                        verified: true,
                      })
                    }
                  >
                    选定签约
                  </button>
                )}
              </div>
            </article>
          ))}
        </div>
      )}
      {canSelect && tiers.length > 0 && (
        <Confirm
          checked={verified}
          onChange={setVerified}
          label="已核对各档配置、售价与交期差异，确认可选定签约档"
        />
      )}
      {canManage && primary && (
        <div className="sl-actions">
          <span>从主档派生：</span>
          {CLONE_TARGETS.filter((code) => !existing.has(code)).map((code) => (
            <button
              key={code}
              disabled={busy || existing.size >= 3}
              onClick={() =>
                run("clone-tier", {
                  source_tier: primary,
                  tier: code,
                  tier_label: tierLabel[code],
                })
              }
            >
              派生{tierLabel[code]}
            </button>
          ))}
        </div>
      )}
      {tiers.length > 0 && (
        <div className="sl-actions">
          <button disabled={busy} onClick={() => exportPdf(false)}>
            导出客户版对比 PDF
          </button>
          {flow.permissions?.cost && (
            <button disabled={busy} onClick={() => exportPdf(true)}>
              导出内部评审版对比 PDF
            </button>
          )}
        </div>
      )}
      {error && (
        <p className="pl-warn" role="alert">
          {error}
        </p>
      )}
    </section>
  );
}
