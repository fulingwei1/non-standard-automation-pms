import { useEffect, useState } from "react";
import { PageHeader } from "../../components/layout";
import { Button } from "../../components/ui";
import { usePermission } from "../../hooks/usePermission";
import { api } from "../../services/api/client";
import {
  CostPanel,
  ReturnPanel,
  TransferForm,
  TransferTable,
} from "./panels";

const prefix = "/cross-project-transfers";
const tabs = [
  { id: "transfers", label: "调拨申请与审批" },
  { id: "costs", label: "双边成本对账单" },
  { id: "returns", label: "余料退库流水" },
];
const statusLabel = {
  DRAFT: "草稿",
  PENDING: "待审批",
  APPROVED: "已审批",
  REJECTED: "已驳回",
  EXECUTED: "已执行",
  CANCELLED: "已取消",
};

function errText(e) {
  const v = e?.response?.data?.detail || e?.response?.data?.message;
  return typeof v === "string" ? v : "请求失败，请稍后重试";
}

export default function CrossProjectTransfer() {
  const { hasPermission, isLoading } = usePermission();
  const canView = hasPermission("inventory:view");
  const canEdit = hasPermission("inventory:update");
  const [tab, setTab] = useState("transfers");
  const [transfers, setTransfers] = useState([]);
  const [costs, setCosts] = useState([]);
  const [returns, setReturns] = useState([]);
  const [impact, setImpact] = useState(null);
  const [message, setMessage] = useState("");
  const [form, setForm] = useState({
    from_project_id: "",
    to_project_id: "",
    material_id: "",
    quantity: "",
    unit_price: "",
    transfer_reason: "",
    require_return: false,
    idempotency_key: "",
  });
  const [returnForm, setReturnForm] = useState({
    project_id: "",
    material_id: "",
    quantity: "",
    unit_price: "",
    return_type: "GOOD",
    idempotency_key: "",
  });

  const loadAll = async () => {
    if (!canView) return;
    const [t, c, r] = await Promise.all([
      api.get(prefix, { params: { page: 1, page_size: 50 } }),
      api.get(`${prefix}/cost-pairs`, { params: { page: 1, page_size: 50 } }),
      api.get(`${prefix}/returns`, { params: { page: 1, page_size: 50 } }),
    ]);
    setTransfers(t.data.items || []);
    setCosts(c.data.items || []);
    setReturns(r.data.items || []);
  };

  useEffect(() => {
    if (!isLoading && canView) {
      loadAll().catch((e) => setMessage(errText(e)));
    }
  }, [isLoading, canView]);

  const previewImpact = async () => {
    if (!form.from_project_id || !form.material_id || !form.quantity) return;
    try {
      const res = await api.post(`${prefix}/impact-preview`, {
        from_project_id: Number(form.from_project_id),
        material_id: Number(form.material_id),
        quantity: form.quantity,
      });
      setImpact(res.data);
    } catch (e) {
      setMessage(errText(e));
    }
  };

  const submitTransfer = async () => {
    try {
      await api.post(prefix, {
        from_project_id: Number(form.from_project_id),
        to_project_id: Number(form.to_project_id),
        material_id: Number(form.material_id),
        quantity: form.quantity,
        unit_price: form.unit_price || undefined,
        transfer_reason: form.transfer_reason,
        require_return: !!form.require_return,
        idempotency_key: form.idempotency_key || undefined,
      });
      setMessage("调拨申请已提交");
      await loadAll();
    } catch (e) {
      setMessage(errText(e));
    }
  };

  const approve = async (id, approved) => {
    try {
      await api.post(`${prefix}/${id}/approve`, {
        approved,
        approval_note: approved ? "同意调拨" : "驳回",
      });
      await loadAll();
    } catch (e) {
      setMessage(errText(e));
    }
  };

  const execute = async (id) => {
    try {
      await api.post(`${prefix}/${id}/execute`, {});
      setMessage("已执行双边记账");
      await loadAll();
    } catch (e) {
      setMessage(errText(e));
    }
  };

  const submitReturn = async () => {
    try {
      await api.post(`${prefix}/returns`, {
        project_id: Number(returnForm.project_id),
        material_id: Number(returnForm.material_id),
        quantity: returnForm.quantity,
        unit_price: returnForm.unit_price || undefined,
        return_type: returnForm.return_type,
        idempotency_key: returnForm.idempotency_key || undefined,
      });
      setMessage("退库冲回已完成");
      await loadAll();
    } catch (e) {
      setMessage(errText(e));
    }
  };

  const exportCsv = (path, name) => {
    window.open(`/api/v1${prefix}/${path}/export`, "_blank");
    setMessage(`已触发导出：${name}`);
  };

  if (isLoading) return <p className="p-6">正在核对权限…</p>;
  if (!canView) {
    return (
      <p className="p-6">
        当前账号缺少 inventory:view 权限，无法打开跨项目调拨与退料冲回工作台。
      </p>
    );
  }

  return (
    <div className="space-y-6 p-6">
      <PageHeader
        title="跨项目调拨与退料冲回"
        description="源项目借料调出、目标项目补计成本、余料退公共仓红字冲回，单事务双边记账。"
      />
      {message ? (
        <div className="rounded-md border border-slate-200 bg-slate-50 px-3 py-2 text-sm">
          {message}
        </div>
      ) : null}
      <div className="flex flex-wrap gap-2">
        {tabs.map((item) => (
          <Button
            key={item.id}
            variant={tab === item.id ? "default" : "outline"}
            onClick={() => setTab(item.id)}
          >
            {item.label}
          </Button>
        ))}
      </div>

      {tab === "transfers" ? (
        <div className="grid gap-6 lg:grid-cols-2">
          <TransferForm
            form={form}
            setForm={setForm}
            impact={impact}
            canEdit={canEdit}
            onPreview={previewImpact}
            onSubmit={submitTransfer}
          />
          <TransferTable
            transfers={transfers}
            statusLabel={statusLabel}
            canEdit={canEdit}
            onApprove={approve}
            onExecute={execute}
          />
        </div>
      ) : null}

      {tab === "costs" ? (
        <CostPanel costs={costs} onExport={() => exportCsv("cost-pairs", "成本对账单")} />
      ) : null}

      {tab === "returns" ? (
        <ReturnPanel
          form={returnForm}
          setForm={setReturnForm}
          returns={returns}
          canEdit={canEdit}
          onSubmit={submitReturn}
          onExport={() => exportCsv("returns", "退库流水")}
        />
      ) : null}
    </div>
  );
}
