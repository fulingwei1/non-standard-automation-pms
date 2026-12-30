import { useCallback, useEffect, useRef, useState } from "react";
import { PageHeader } from "../components/layout";
import {
  Badge,
  Button,
  Card,
  CardContent,
  CardHeader,
  CardTitle,
  Input,
  Label,
  Textarea,
} from "../components/ui";
import { aiEvidenceApi } from "../services/api/aiEvidence";

const DOC_TYPE_LABEL = {
  CONTRACT: "合同",
  ACCEPTANCE: "验收单",
  LOGISTICS_RECEIPT: "物流签收单",
  BANK_RECEIPT: "银行回单",
  INVOICE: "发票",
  UNKNOWN: "未识别",
};

const CONFLICT_LABEL = {
  MISSING_SEAL_OR_SIGN: "缺章/缺签",
  COUNTERPARTY_MISMATCH: "主体不一致",
  AMOUNT_MISMATCH: "金额差异",
  DATE_ANOMALY: "日期异常",
  DUPLICATE_OR_LOW_CONFIDENCE: "重复/低置信度",
};

const selectClass =
  "form-control-theme flex h-10 w-full rounded-md border border-slate-200 bg-white px-3 py-2 text-sm text-slate-900 dark:border-slate-700 dark:bg-slate-900 dark:text-slate-100";

function SummaryCards({ summary }) {
  const items = [
    { label: "已入库原件", value: summary?.total_documents ?? 0 },
    { label: "已自动挂接", value: summary?.auto_linked_count ?? 0 },
    { label: "待人工复核", value: summary?.pending_review_count ?? 0 },
    { label: "红灯冲突", value: summary?.conflict_count ?? 0 },
  ];
  return (
    <div className="grid gap-4 md:grid-cols-4" data-testid="ai-evidence-summary">
      {items.map((item) => (
        <Card key={item.label} hover={false}>
          <CardHeader className="pb-2">
            <CardTitle className="text-sm text-muted-foreground">{item.label}</CardTitle>
          </CardHeader>
          <CardContent>
            <div className="text-2xl font-semibold text-foreground">{item.value}</div>
          </CardContent>
        </Card>
      ))}
    </div>
  );
}

function UploadZone({ docType, onUploaded, busy }) {
  const [dragOver, setDragOver] = useState(false);
  const inputRef = useRef(null);

  const handleFiles = async (fileList) => {
    const files = Array.from(fileList || []);
    if (!files.length) return;
    if (files.length === 1) {
      await aiEvidenceApi.upload(files[0], docType || undefined);
    } else {
      await aiEvidenceApi.uploadBatch(files, docType || undefined);
    }
    onUploaded?.();
  };

  return (
    <div
      data-testid="ai-evidence-upload"
      className={`rounded-lg border border-dashed p-6 text-center transition-colors ${
        dragOver ? "border-sky-400 bg-sky-500/10" : "border-border bg-card-muted"
      }`}
      onDragOver={(e) => {
        e.preventDefault();
        setDragOver(true);
      }}
      onDragLeave={() => setDragOver(false)}
      onDrop={async (e) => {
        e.preventDefault();
        setDragOver(false);
        await handleFiles(e.dataTransfer.files);
      }}
    >
      <p className="text-sm text-foreground mb-3">
        拖拽或选择合同 / 验收单 / 物流签收单 / 银行回单 / 发票（PDF、PNG、JPG、WEBP）
      </p>
      <Button
        type="button"
        disabled={busy}
        onClick={() => inputRef.current?.click()}
      >
        {busy ? "上传中…" : "选择文件上传"}
      </Button>
      <input
        ref={inputRef}
        type="file"
        className="hidden"
        multiple
        accept=".pdf,.png,.jpg,.jpeg,.webp"
        disabled={busy}
        onChange={async (e) => {
          await handleFiles(e.target.files);
          e.target.value = "";
        }}
      />
    </div>
  );
}

function DocumentQueue({
  items,
  selectedId,
  onSelect,
  conflictFilter,
  onConflictFilter,
}) {
  return (
    <div className="space-y-3" data-testid="ai-evidence-queue">
      <div className="flex items-center gap-2">
        <Label className="text-xs text-muted-foreground">红灯筛选</Label>
        <select
          className={selectClass}
          value={conflictFilter || ""}
          onChange={(e) => onConflictFilter(e.target.value || null)}
        >
          <option value="">全部</option>
          {Object.entries(CONFLICT_LABEL).map(([k, v]) => (
            <option key={k} value={k}>
              {v}
            </option>
          ))}
        </select>
      </div>
      <div className="space-y-2 max-h-[560px] overflow-y-auto">
        {!items?.length && (
          <p className="text-sm text-muted-foreground py-8 text-center">暂无原件</p>
        )}
        {items?.map((doc) => (
          <button
            key={doc.id}
            type="button"
            onClick={() => onSelect(doc.id)}
            className={`w-full text-left rounded-md border px-3 py-2 transition-colors ${
              selectedId === doc.id
                ? "border-sky-400 bg-sky-500/15"
                : "border-border bg-card-muted hover:bg-surface-300"
            }`}
          >
            <div className="flex items-center justify-between gap-2">
              <span className="text-sm text-foreground truncate">
                {doc.original_filename}
              </span>
              {doc.has_conflict && <Badge variant="destructive">红灯</Badge>}
            </div>
            <div className="mt-1 flex flex-wrap gap-2 text-xs text-muted-foreground">
              <span>{DOC_TYPE_LABEL[doc.doc_type] || doc.doc_type}</span>
              <span>{doc.status}</span>
              {doc.doc_no && <span>{doc.doc_no}</span>}
            </div>
          </button>
        ))}
      </div>
    </div>
  );
}

function DetailPanel({ detail, onRefresh }) {
  const [form, setForm] = useState({});
  const [saving, setSaving] = useState(false);

  useEffect(() => {
    if (!detail) {
      setForm({});
      return;
    }
    setForm({
      doc_type: detail.doc_type || "",
      doc_no: detail.doc_no || "",
      counterparty_name: detail.counterparty_name || "",
      amount: detail.amount ?? "",
      doc_date: detail.doc_date || "",
      has_seal_or_signature: detail.has_seal_or_signature || "UNKNOWN",
      review_note: detail.review_note || "",
    });
  }, [detail]);

  if (!detail) {
    return (
      <p className="text-sm text-muted-foreground py-12 text-center">
        请选择左侧原件查看抽取结果与匹配候选
      </p>
    );
  }

  const saveFields = async () => {
    setSaving(true);
    try {
      const body = {
        ...form,
        amount: form.amount === "" ? null : form.amount,
        doc_date: form.doc_date || null,
      };
      await aiEvidenceApi.reviewFields(detail.id, body);
      onRefresh?.(detail.id);
    } finally {
      setSaving(false);
    }
  };

  return (
    <div className="space-y-6" data-testid="ai-evidence-detail">
      <div className="grid gap-3 md:grid-cols-2">
        <div>
          <Label>单据类型</Label>
          <select
            className={selectClass}
            value={form.doc_type}
            onChange={(e) => setForm((s) => ({ ...s, doc_type: e.target.value }))}
          >
            {Object.entries(DOC_TYPE_LABEL).map(([k, v]) => (
              <option key={k} value={k}>
                {v}
              </option>
            ))}
          </select>
        </div>
        <div>
          <Label>单据号</Label>
          <Input
            value={form.doc_no}
            onChange={(e) => setForm((s) => ({ ...s, doc_no: e.target.value }))}
          />
        </div>
        <div>
          <Label>对方主体</Label>
          <Input
            value={form.counterparty_name}
            onChange={(e) =>
              setForm((s) => ({ ...s, counterparty_name: e.target.value }))
            }
          />
        </div>
        <div>
          <Label>金额</Label>
          <Input
            value={form.amount}
            onChange={(e) => setForm((s) => ({ ...s, amount: e.target.value }))}
          />
        </div>
        <div>
          <Label>单据日期</Label>
          <Input
            type="date"
            value={form.doc_date || ""}
            onChange={(e) => setForm((s) => ({ ...s, doc_date: e.target.value }))}
          />
        </div>
        <div>
          <Label>盖章/签字</Label>
          <select
            className={selectClass}
            value={form.has_seal_or_signature}
            onChange={(e) =>
              setForm((s) => ({ ...s, has_seal_or_signature: e.target.value }))
            }
          >
            <option value="YES">有</option>
            <option value="NO">无</option>
            <option value="UNKNOWN">未知</option>
          </select>
        </div>
        <div className="md:col-span-2">
          <Label>复核说明</Label>
          <Textarea
            value={form.review_note}
            onChange={(e) =>
              setForm((s) => ({ ...s, review_note: e.target.value }))
            }
            rows={2}
          />
        </div>
      </div>
      <div className="flex flex-wrap gap-2">
        <Button onClick={saveFields} disabled={saving}>
          {saving ? "保存中…" : "保存人工修正"}
        </Button>
        <Button
          variant="outline"
          onClick={async () => {
            await aiEvidenceApi.reExtract(detail.id);
            onRefresh?.(detail.id);
          }}
        >
          重新识别
        </Button>
        <span className="text-xs text-muted-foreground self-center">
          置信度 {Number(detail.confidence || 0).toFixed(2)} ·{" "}
          {detail.extractor_provider || "-"}
        </span>
      </div>

      <div>
        <h3 className="text-sm font-medium text-foreground mb-2">红灯冲突</h3>
        {!detail.conflicts?.length && (
          <p className="text-sm text-muted-foreground">无冲突</p>
        )}
        <ul className="space-y-2">
          {detail.conflicts?.map((c, idx) => (
            <li
              key={`${c.code}-${idx}`}
              className="rounded border border-red-500/30 bg-red-500/10 px-3 py-2 text-sm"
            >
              <span className="font-medium text-red-700 dark:text-red-300">
                {CONFLICT_LABEL[c.code] || c.code}
              </span>
              <span className="text-foreground"> — {c.message}</span>
            </li>
          ))}
        </ul>
      </div>

      <div>
        <h3 className="text-sm font-medium text-foreground mb-2">自动匹配候选</h3>
        {!detail.candidates?.length && (
          <p className="text-sm text-muted-foreground">暂无候选</p>
        )}
        <div className="space-y-2">
          {detail.candidates?.map((c) => (
            <div
              key={`${c.target_type}-${c.target_id}`}
              className="flex items-center justify-between gap-3 rounded border border-border px-3 py-2"
            >
              <div className="text-sm">
                <div className="text-foreground">
                  {c.target_type} #{c.target_id}{" "}
                  {c.target_ref ? `(${c.target_ref})` : ""}
                </div>
                <div className="text-xs text-muted-foreground">
                  匹配分 {Number(c.match_score).toFixed(2)} ·{" "}
                  {(c.match_reasons || []).join(", ")} · {c.link_status}
                </div>
              </div>
              <Button
                size="sm"
                onClick={async () => {
                  await aiEvidenceApi.confirmLink(detail.id, {
                    target_type: c.target_type,
                    target_id: c.target_id,
                    target_ref: c.target_ref,
                    project_id: c.project_id,
                    match_score: c.match_score,
                    match_reasons: c.match_reasons,
                  });
                  onRefresh?.(detail.id);
                }}
              >
                一键挂接
              </Button>
            </div>
          ))}
        </div>
      </div>

      <div>
        <h3 className="text-sm font-medium text-foreground mb-2">已确认关联</h3>
        {!detail.links?.filter((l) => l.link_status === "CONFIRMED").length && (
          <p className="text-sm text-muted-foreground">暂无确认关联</p>
        )}
        {detail.links
          ?.filter((l) => l.link_status === "CONFIRMED")
          .map((l) => (
            <div
              key={l.id}
              className="flex items-center justify-between rounded border border-emerald-500/20 px-3 py-2 mb-2 text-sm"
            >
              <span>
                {l.target_type} #{l.target_id} {l.target_ref || ""}
              </span>
              <Button
                size="sm"
                variant="outline"
                onClick={async () => {
                  await aiEvidenceApi.unlink(detail.id, l.id);
                  onRefresh?.(detail.id);
                }}
              >
                解除
              </Button>
            </div>
          ))}
      </div>
    </div>
  );
}

export default function AiEvidenceWorkbench() {
  const [summary, setSummary] = useState(null);
  const [items, setItems] = useState([]);
  const [selectedId, setSelectedId] = useState(null);
  const [detail, setDetail] = useState(null);
  const [docType, setDocType] = useState("");
  const [conflictFilter, setConflictFilter] = useState(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(null);

  const unwrap = (res) =>
    res?.formatted ?? res?.data?.data ?? res?.data ?? res;

  const loadList = useCallback(async () => {
    const params = { page: 1, page_size: 50 };
    if (conflictFilter) params.conflict_code = conflictFilter;
    if (docType) params.doc_type = docType;
    const [dashRes, listRes] = await Promise.all([
      aiEvidenceApi.getDashboard(),
      aiEvidenceApi.listDocuments(params),
    ]);
    const dash = unwrap(dashRes);
    const list = unwrap(listRes);
    setSummary(dash);
    setItems(list?.items || []);
  }, [conflictFilter, docType]);

  const loadDetail = useCallback(async (id) => {
    if (!id) {
      setDetail(null);
      return;
    }
    const res = await aiEvidenceApi.getDocument(id);
    setDetail(unwrap(res));
  }, []);

  const refresh = useCallback(async () => {
    setBusy(true);
    setError(null);
    try {
      await loadList();
      if (selectedId) await loadDetail(selectedId);
    } catch (e) {
      console.error(e);
      setError(e?.message || "加载失败");
    } finally {
      setBusy(false);
    }
  }, [loadList, loadDetail, selectedId]);

  useEffect(() => {
    refresh();
  }, [refresh]);

  useEffect(() => {
    if (selectedId) loadDetail(selectedId);
  }, [selectedId, loadDetail]);

  return (
    <div className="space-y-6">
      <PageHeader
        title="AI 文档识别及证据关联"
        description="上传合同/验收/物流/回单/发票原件，自动抽取结构化字段并挂接业务单据，红灯冲突人工复核。"
      />
      {error && (
        <div className="status-danger rounded px-3 py-2 text-sm">
          {error}
        </div>
      )}
      <SummaryCards summary={summary} />

      <Card hover={false}>
        <CardHeader className="pb-2">
          <CardTitle className="text-base">上传识别</CardTitle>
        </CardHeader>
        <CardContent className="space-y-3">
          <div className="flex items-center gap-3">
            <Label className="text-sm text-muted-foreground whitespace-nowrap">
              单据类型（可选）
            </Label>
            <select
              className={`${selectClass} max-w-xs`}
              value={docType}
              onChange={(e) => setDocType(e.target.value)}
            >
              <option value="">AI 自动识别</option>
              {Object.entries(DOC_TYPE_LABEL)
                .filter(([k]) => k !== "UNKNOWN")
                .map(([k, v]) => (
                  <option key={k} value={k}>
                    {v}
                  </option>
                ))}
            </select>
          </div>
          <UploadZone
            docType={docType}
            busy={busy}
            onUploaded={async () => {
              await loadList();
            }}
          />
        </CardContent>
      </Card>

      <div className="grid gap-6 lg:grid-cols-12">
        <Card hover={false} className="lg:col-span-4">
          <CardHeader className="pb-2">
            <CardTitle className="text-base">原件队列</CardTitle>
          </CardHeader>
          <CardContent>
            <DocumentQueue
              items={items}
              selectedId={selectedId}
              onSelect={setSelectedId}
              conflictFilter={conflictFilter}
              onConflictFilter={setConflictFilter}
            />
          </CardContent>
        </Card>
        <Card hover={false} className="lg:col-span-8">
          <CardHeader className="pb-2">
            <CardTitle className="text-base">结构化核对与关联</CardTitle>
          </CardHeader>
          <CardContent>
            <DetailPanel
              detail={detail}
              onRefresh={async (id) => {
                await loadList();
                await loadDetail(id);
              }}
            />
          </CardContent>
        </Card>
      </div>
    </div>
  );
}
