/**
 * Helpers for MobileFieldAcceptance page.
 */

export const EVIDENCE_TYPES = [
  { value: "FINAL_REPORT", label: "终验单" },
  { value: "RECEIPT", label: "签收单" },
  { value: "EMAIL_CONFIRMATION", label: "邮件确认" },
  { value: "SYSTEM_SCREENSHOT", label: "系统截屏" },
  { value: "OTHER", label: "其他" },
];

export const SEAL_TYPES = [
  { value: "CUSTOMER_OFFICIAL", label: "客户公章" },
  { value: "ACCEPTANCE_SPECIAL", label: "验收专用章" },
  { value: "AUTHORIZED_SIGNATURE", label: "授权人签字" },
  { value: "OTHER", label: "其他" },
];

export function statusLabel(order) {
  if (order?.pending_signed_document && !order?.is_officially_completed) {
    return "缺客户签署件";
  }
  if (order?.is_officially_completed) return "正式完成";
  const status = String(order?.status || "").toUpperCase();
  return (
    {
      DRAFT: "草稿",
      PENDING: "待开始",
      IN_PROGRESS: "进行中",
      COMPLETED: "已完成",
      PENDING_SIGN: "待补签署件",
      PENDING_APPROVAL: "审批中",
      APPROVED: "已审批",
    }[status] || status || "未知"
  );
}

export function isMissingSignedEvidence(order) {
  if (!order) return false;
  if (order.pending_signed_document && !order.is_officially_completed) {
    return true;
  }
  return (
    !order.is_officially_completed &&
    String(order.acceptance_type || "").toUpperCase() === "FINAL" &&
    String(order.status || "").toUpperCase() === "COMPLETED"
  );
}

export function todayIsoDate() {
  return new Date().toISOString().slice(0, 10);
}
