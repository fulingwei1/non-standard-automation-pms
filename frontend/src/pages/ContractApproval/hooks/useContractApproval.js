import { useState, useMemo, useCallback, useEffect } from "react";
import { contractApi } from "../../../services/api";
import {
  normalizeContractApprovalList,
  unwrapApprovalList,
} from "../../../utils/contractApprovalMapper";

export function useContractApproval() {
  const [activeTab, setActiveTab] = useState("pending");
  const [searchTerm, setSearchTerm] = useState("");
  const [pendingApprovals, setPendingApprovals] = useState([]);
  const [approvalHistory, setApprovalHistory] = useState([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState(null);

  const [selectedApproval, setSelectedApproval] = useState(null);
  const [showDetailDialog, setShowDetailDialog] = useState(false);
  const [approvalComments, setApprovalComments] = useState("");
  const [actionLoading, setActionLoading] = useState(false);
  const [actionError, setActionError] = useState(null);

  const fetchApprovals = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const pendingRes = await contractApi.getPendingApprovals();
      setPendingApprovals(
        normalizeContractApprovalList(unwrapApprovalList(pendingRes)),
      );

      const historyRes = await contractApi.getApprovalHistoryList();
      setApprovalHistory(
        normalizeContractApprovalList(unwrapApprovalList(historyRes)),
      );
    } catch (err) {
      console.error("Failed to load contract approvals:", err);
      setError("加载合同审批数据失败");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    fetchApprovals();
  }, [fetchApprovals]);

  const filteredApprovals = useMemo(() => {
    const approvals =
      activeTab === "pending" ? pendingApprovals : approvalHistory;
    if (!searchTerm) return approvals;
    const searchLower = searchTerm.toLowerCase();
    return approvals.filter(
      (item) =>
        (item.title || "").toLowerCase().includes(searchLower) ||
        (item.customerName || "").toLowerCase().includes(searchLower) ||
        (item.submitter || "").toLowerCase().includes(searchLower)
    );
  }, [searchTerm, activeTab, pendingApprovals, approvalHistory]);

  const handleViewDetail = useCallback((approval) => {
    setSelectedApproval(approval);
    setActionError(null);
    setApprovalComments("");
    setShowDetailDialog(true);
  }, []);

  const handleCloseDialog = useCallback(() => {
    setShowDetailDialog(false);
    setApprovalComments("");
    setActionError(null);
  }, []);

  const moveSelectedToHistory = useCallback(
    (status) => {
      if (!selectedApproval) return;
      const now = new Date();
      const historyItem = {
        ...selectedApproval,
        status,
        approveTime: now.toLocaleString("zh-CN"),
        comments: approvalComments || selectedApproval.comments,
        approver: selectedApproval.approver || "当前用户",
        amount: selectedApproval.amount ?? selectedApproval.contract_amount ?? 0,
        customerName:
          selectedApproval.customerName || selectedApproval.customer_name || "",
        title:
          selectedApproval.title ||
          selectedApproval.contract_code ||
          "合同审批",
      };
      setPendingApprovals((prev) =>
        prev.filter((a) => a.id !== selectedApproval.id)
      );
      setApprovalHistory((prev) => [historyItem, ...prev]);
    },
    [selectedApproval, approvalComments]
  );

  const handleApprove = useCallback(async () => {
    const taskId = selectedApproval?.task_id ?? selectedApproval?.id;
    if (!taskId || actionLoading) return;
    setActionLoading(true);
    setActionError(null);
    try {
      await contractApi.approvalAction(taskId, {
        task_id: taskId,
        action: "approve",
        comment: approvalComments || undefined,
      });
      moveSelectedToHistory("approved");
      handleCloseDialog();
    } catch (err) {
      console.error("Failed to approve contract:", err);
      setActionError("审批通过失败，请稍后重试");
    } finally {
      setActionLoading(false);
    }
  }, [selectedApproval, actionLoading, approvalComments, moveSelectedToHistory, handleCloseDialog]);

  const handleReject = useCallback(async () => {
    const taskId = selectedApproval?.task_id ?? selectedApproval?.id;
    if (!taskId || actionLoading) return;
    setActionLoading(true);
    setActionError(null);
    try {
      await contractApi.approvalAction(taskId, {
        task_id: taskId,
        action: "reject",
        comment: approvalComments || "审批驳回",
      });
      moveSelectedToHistory("rejected");
      handleCloseDialog();
    } catch (err) {
      console.error("Failed to reject contract:", err);
      setActionError("审批驳回失败，请稍后重试");
    } finally {
      setActionLoading(false);
    }
  }, [selectedApproval, actionLoading, approvalComments, moveSelectedToHistory, handleCloseDialog]);

  return {
    activeTab,
    setActiveTab,
    searchTerm,
    setSearchTerm,
    pendingApprovals,
    approvalHistory,
    filteredApprovals,
    loading,
    error,
    fetchApprovals,
    selectedApproval,
    showDetailDialog,
    approvalComments,
    setApprovalComments,
    actionLoading,
    actionError,
    handleViewDetail,
    handleCloseDialog,
    handleApprove,
    handleReject,
  };
}
