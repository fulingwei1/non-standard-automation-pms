import { describe, it, expect, vi, beforeEach } from "vitest";
import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";

vi.mock('../services/api', async (importOriginal) => {
  const actual = await importOriginal();
  return {
    ...actual,
    contractApi: {
    list: vi.fn(),
    getPendingApprovals: vi.fn(),
    getApprovalHistoryList: vi.fn(),
    approvalAction: vi.fn(),
  },
  };
});

import ContractApproval from "./ContractApproval";
import { contractApi } from "../services/api";

function renderPage() {
  return render(
    <MemoryRouter>
      <ContractApproval />
    </MemoryRouter>,
  );
}

describe("ContractApproval page", () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it("approves a pending item and moves it to history", async () => {
    const pendingItem = {
      task_id: 1,
      contract_code: "合同A",
      customer_name: "客户A",
      project_name: "项目A",
      initiator_name: "张三",
      submitted_at: "2026-01-01 10:00",
      contract_amount: 100000,
    };

    contractApi.getPendingApprovals.mockResolvedValue({
      data: { data: { items: [pendingItem] } },
    });
    contractApi.getApprovalHistoryList.mockResolvedValue({
      data: { data: { items: [] } },
    });
    contractApi.approvalAction.mockResolvedValue({ data: { status: "OK" } });

    renderPage();

    await screen.findByText("合同A");

    await userEvent.click(screen.getByText("审批").closest("button"));
    await screen.findByText("审批详情");

    await userEvent.type(
      screen.getByPlaceholderText("请输入审批意见..."),
      "同意，按当前条款执行",
    );

    await userEvent.click(screen.getByText("批准").closest("button"));

    await waitFor(() => {
      expect(contractApi.approvalAction).toHaveBeenCalledWith(1, {
        task_id: 1,
        action: "approve",
        comment: "同意，按当前条款执行",
      });
    });

    await waitFor(() => {
      expect(screen.queryByText("审批详情")).not.toBeInTheDocument();
    });

    await userEvent.click(screen.getByText("审批历史 (1)").closest("button"));
    const historyTitle = await screen.findByText("合同A");
    expect(within(historyTitle.parentElement).getByText("已批准")).toBeInTheDocument();
  });

  it("rejects a pending item and moves it to history", async () => {
    const pendingItem = {
      task_id: 2,
      contract_code: "合同B",
      customer_name: "客户B",
      project_name: "项目B",
      initiator_name: "李四",
      submitted_at: "2026-01-02 11:00",
      contract_amount: 50000,
    };

    contractApi.getPendingApprovals.mockResolvedValue({
      data: { data: { items: [pendingItem] } },
    });
    contractApi.getApprovalHistoryList.mockResolvedValue({
      data: { data: { items: [] } },
    });
    contractApi.approvalAction.mockResolvedValue({ data: { status: "OK" } });

    renderPage();

    await screen.findByText("合同B");

    await userEvent.click(screen.getByText("审批").closest("button"));
    await screen.findByText("审批详情");

    await userEvent.click(screen.getByText("拒绝").closest("button"));

    await waitFor(() => {
      expect(contractApi.approvalAction).toHaveBeenCalledWith(2, {
        task_id: 2,
        action: "reject",
        comment: "审批驳回",
      });
    });

    await userEvent.click(screen.getByText("审批历史 (1)").closest("button"));
    const historyTitle = await screen.findByText("合同B");
    expect(within(historyTitle.parentElement).getByText("已拒绝")).toBeInTheDocument();
  });

  it("shows error and keeps item pending when approval API fails", async () => {
    const pendingItem = {
      task_id: 3,
      contract_code: "合同C",
      customer_name: "客户C",
      project_name: "项目C",
      initiator_name: "王五",
      submitted_at: "2026-01-03 12:00",
      contract_amount: 12345,
    };

    contractApi.getPendingApprovals.mockResolvedValue({
      data: { data: { items: [pendingItem] } },
    });
    contractApi.getApprovalHistoryList.mockResolvedValue({
      data: { data: { items: [] } },
    });
    contractApi.approvalAction.mockRejectedValue(new Error("network error"));

    renderPage();

    await screen.findByText("合同C");

    await userEvent.click(screen.getByText("审批").closest("button"));
    await screen.findByText("审批详情");

    await userEvent.click(screen.getByText("批准").closest("button"));

    await waitFor(() => {
      expect(contractApi.approvalAction).toHaveBeenCalledWith(3, {
        task_id: 3,
        action: "approve",
        comment: undefined,
      });
    });

    expect(screen.getByText("审批详情")).toBeInTheDocument();
    expect(
      screen.getByText("审批通过失败，请稍后重试"),
    ).toBeInTheDocument();

    const dialog = screen.getByText("审批详情").closest('[role="dialog"]');
    await userEvent.click(within(dialog).getByText("取消").closest("button"));

    expect(await screen.findByText("合同C")).toBeInTheDocument();
    await userEvent.click(screen.getByText("审批历史 (0)").closest("button"));
    expect(screen.queryByText("合同C")).not.toBeInTheDocument();
  });
});
