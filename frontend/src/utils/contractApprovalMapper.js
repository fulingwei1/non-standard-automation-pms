/**
 * 合同审批列表字段归一化
 * 后端 pending/history: task_id, contract_code, customer_name, contract_amount
 */

const STATUS_MAP = {
  APPROVED: "approved",
  REJECTED: "rejected",
  PENDING: "pending",
  approved: "approved",
  rejected: "rejected",
  pending: "pending",
};

export function unwrapApprovalList(response) {
  const payload = response?.data?.data ?? response?.data ?? response ?? {};
  if (Array.isArray(payload)) {
    return payload;
  }
  if (Array.isArray(payload.items)) {
    return payload.items;
  }
  return [];
}

export function normalizeContractApprovalItem(item = {}) {
  const status = STATUS_MAP[item.status] || item.status || "pending";
  const amount = item.contract_amount ?? item.amount ?? item.totalAmount ?? 0;
  const customerName = item.customer_name || item.customerName || item.customerShort || "";
  const title = item.contract_code || item.title || item.contractCode || "合同审批";

  return {
    ...item,
    id: item.task_id ?? item.id,
    task_id: item.task_id ?? item.id,
    title,
    customerName,
    customerShort: customerName,
    customer_name: customerName,
    submitter: item.initiator_name || item.submitter || "",
    submitTime: item.submitted_at || item.submitTime || "",
    totalAmount: amount,
    amount,
    projectName: item.project_name || item.projectName || "",
    type: item.type || "contract",
    priority: String(item.urgency || item.priority || "medium").toLowerCase(),
    status,
    comments: item.comment || item.comments || "",
    approveTime: item.completed_at || item.approveTime || "",
    approver: item.approver || "",
  };
}

export function normalizeContractApprovalList(items) {
  if (!Array.isArray(items)) {
    return [];
  }
  return items.map((item) => normalizeContractApprovalItem(item));
}
