import { useCallback, useEffect, useState } from "react";
import { PageHeader } from "../../components/layout/PageHeader";
import {
  Badge,
  Button,
  Card,
  CardContent,
  EmptyState,
  LoadingSpinner,
} from "../../components/ui";
import { contractSealGuardApi } from "../../services/api/contractSealGuard";
import { api } from "../../services/api/client";

const NODE_LABELS = {
  TECH_ENGINEERING: "技术/工程",
  MARGIN_FINANCE: "毛利财务",
  LEGAL_RISK: "法务风控",
  GM_FINAL: "总经理终审",
};

function statusBadge(status) {
  const map = {
    COUNTERSIGNING: "secondary",
    COUNTERSIGN_PASSED: "default",
    EVIDENCE_PENDING: "secondary",
    EVIDENCE_COMPLETE: "default",
    BLOCKED: "danger",
  };
  return map[status] || "outline";
}

export default function ContractSealGuardPage() {
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);
  const [workbench, setWorkbench] = useState(null);
  const [hashInput, setHashInput] = useState("");
  const [evidenceId, setEvidenceId] = useState("");
  const [verifyResult, setVerifyResult] = useState(null);
  const [verifying, setVerifying] = useState(false);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await contractSealGuardApi.workbench();
      setWorkbench(res.data);
    } catch (err) {
      console.error("加载合同用印工作台失败:", err);
      setError(err?.response?.data?.detail || err.message || "加载失败");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  const handleVerify = async () => {
    setVerifying(true);
    setVerifyResult(null);
    try {
      const payload = { content_text: hashInput };
      if (evidenceId) payload.evidence_id = Number(evidenceId);
      const res = await contractSealGuardApi.hashVerify(payload);
      setVerifyResult(res.data);
    } catch (err) {
      console.error("哈希校验失败:", err);
      setVerifyResult({
        matched: false,
        message: err?.response?.data?.detail || "校验失败",
        tampered: true,
      });
    } finally {
      setVerifying(false);
    }
  };

  const handleExport = async () => {
    try {
      const res = await api.get(contractSealGuardApi.auditExportUrl(), {
        responseType: "blob",
      });
      const url = window.URL.createObjectURL(new Blob([res.data]));
      const a = document.createElement("a");
      a.href = url;
      a.download = "contract_seal_guard_audit.csv";
      a.click();
      window.URL.revokeObjectURL(url);
    } catch (err) {
      console.error("导出审计底稿失败:", err);
      setError(err?.response?.data?.detail || "导出失败");
    }
  };

  if (loading) {
    return (
      <div className="space-y-6">
        <PageHeader title="合同用印守卫" />
        <LoadingSpinner />
      </div>
    );
  }

  if (error && !workbench) {
    return (
      <div className="space-y-6">
        <PageHeader title="合同用印守卫" />
        <EmptyState title="加载失败" description={String(error)} />
        <Button onClick={load}>重试</Button>
      </div>
    );
  }

  const pending = workbench?.pending_countersign || [];
  const apps = workbench?.seal_applications || [];
  const overdue = workbench?.overdue_dual_sign || [];
  const backdates = workbench?.backdate_risks || [];
  const seals = workbench?.seal_assets || [];

  return (
    <div className="space-y-6">
      <PageHeader
        title="合同用印守卫"
        description="多部门会签门禁 · 用印登记闭环 · SHA-256 防篡改存证"
        actions={
          <div className="flex gap-2">
            <Button variant="outline" onClick={load}>
              刷新
            </Button>
            <Button onClick={handleExport}>导出审计底稿</Button>
          </div>
        }
      />

      {error ? (
        <p className="text-sm text-red-600" role="alert">
          {String(error)}
        </p>
      ) : null}

      <section className="space-y-3" aria-labelledby="pending-title">
        <h2 id="pending-title" className="text-lg font-semibold">
          待会签合同队列
        </h2>
        {pending.length === 0 ? (
          <EmptyState title="暂无待会签合同" />
        ) : (
          <div className="space-y-3">
            {pending.map((c) => (
              <Card key={c.id}>
                <CardContent className="space-y-2 py-4">
                  <div className="flex flex-wrap items-center gap-2">
                    <span className="font-medium">{c.case_no}</span>
                    <Badge variant={statusBadge(c.status)}>{c.status}</Badge>
                    {c.is_non_standard ? (
                      <Badge variant="secondary">非标</Badge>
                    ) : null}
                  </div>
                  <p className="text-sm text-muted-foreground">
                    {c.contract_ref} · {c.contract_title} · 金额 {c.amount}
                  </p>
                  <ul className="flex flex-wrap gap-2 text-xs">
                    {(c.nodes || []).map((n) => (
                      <li key={n.id}>
                        <Badge
                          variant={
                            n.status === "APPROVED" ? "default" : "outline"
                          }
                        >
                          {NODE_LABELS[n.node_type] || n.node_type}: {n.status}
                          {n.auto_upgraded ? " (升级)" : ""}
                        </Badge>
                      </li>
                    ))}
                  </ul>
                </CardContent>
              </Card>
            ))}
          </div>
        )}
      </section>

      <section className="space-y-3" aria-labelledby="seal-app-title">
        <h2 id="seal-app-title" className="text-lg font-semibold">
          用印申请与保管人登记台账
        </h2>
        <div className="grid gap-4 md:grid-cols-2">
          <Card>
            <CardContent className="space-y-2 py-4">
              <h3 className="font-medium">印章台账</h3>
              {seals.length === 0 ? (
                <p className="text-sm text-muted-foreground">暂无印章</p>
              ) : (
                <ul className="space-y-1 text-sm">
                  {seals.map((s) => (
                    <li key={s.id}>
                      {s.seal_code} · {s.seal_name} · {s.seal_type} · {s.status}
                    </li>
                  ))}
                </ul>
              )}
            </CardContent>
          </Card>
          <Card>
            <CardContent className="space-y-2 py-4">
              <h3 className="font-medium">用印申请</h3>
              {apps.length === 0 ? (
                <p className="text-sm text-muted-foreground">暂无申请</p>
              ) : (
                <ul className="space-y-1 text-sm">
                  {apps.map((a) => (
                    <li key={a.id}>
                      {a.application_no} · 案件 #{a.case_id} · {a.seal_type} ·{" "}
                      {a.status}
                      {a.take_out ? " · 外带" : ""}
                    </li>
                  ))}
                </ul>
              )}
            </CardContent>
          </Card>
        </div>
      </section>

      <section className="space-y-3" aria-labelledby="overdue-title">
        <h2 id="overdue-title" className="text-lg font-semibold text-red-700">
          逾期未回传双签件预警
        </h2>
        {overdue.length === 0 && backdates.length === 0 ? (
          <EmptyState title="暂无逾期或倒签预警" />
        ) : (
          <div className="space-y-2">
            {overdue.map((c) => (
              <Card key={`o-${c.id}`}>
                <CardContent className="py-3 text-sm">
                  <Badge variant="danger">逾期</Badge> {c.case_no} ·{" "}
                  {c.contract_ref} · 截止 {c.dual_sign_due_at || "-"}
                </CardContent>
              </Card>
            ))}
            {backdates.map((c) => (
              <Card key={`b-${c.id}`}>
                <CardContent className="py-3 text-sm">
                  <Badge variant="danger">倒签风险</Badge> {c.case_no} ·
                  签署日 {c.signed_date} · 审批通过{" "}
                  {c.approved_at || "-"}
                </CardContent>
              </Card>
            ))}
          </div>
        )}
      </section>

      <section className="space-y-3" aria-labelledby="hash-title">
        <h2 id="hash-title" className="text-lg font-semibold">
          文件 SHA-256 防篡改验真
        </h2>
        <Card>
          <CardContent className="space-y-3 py-4">
            <label className="block text-sm">
              存证 ID（可选）
              <input
                className="mt-1 w-full rounded border px-3 py-2 text-sm"
                value={evidenceId}
                onChange={(e) => setEvidenceId(e.target.value)}
                placeholder="evidence_id"
              />
            </label>
            <label className="block text-sm">
              文件内容（用于计算哈希）
              <textarea
                className="mt-1 w-full rounded border px-3 py-2 text-sm"
                rows={4}
                value={hashInput}
                onChange={(e) => setHashInput(e.target.value)}
                placeholder="粘贴合同正文或扫描件文本内容"
              />
            </label>
            <Button onClick={handleVerify} disabled={verifying || !hashInput}>
              {verifying ? "校验中..." : "哈希校验"}
            </Button>
            {verifyResult ? (
              <p
                className={
                  verifyResult.matched
                    ? "text-sm text-green-700"
                    : "text-sm text-red-700"
                }
                data-testid="verify-result"
              >
                {verifyResult.message}
                {verifyResult.sha256_hex
                  ? ` · ${verifyResult.sha256_hex.slice(0, 16)}...`
                  : ""}
                {verifyResult.backdate_risk ? " · 倒签风险" : ""}
              </p>
            ) : null}
          </CardContent>
        </Card>
      </section>
    </div>
  );
}
