import { describe, expect, it, vi, beforeEach } from "vitest";
import { render, screen, fireEvent, waitFor } from "@testing-library/react";
import QualityMrbClaimBridge from "./index";
import { api } from "../../services/api/client";
import { usePermission } from "../../hooks/usePermission";

vi.mock("../../services/api/client", () => ({
  api: { get: vi.fn(), post: vi.fn() },
}));
vi.mock("../../hooks/usePermission", () => ({ usePermission: vi.fn() }));
vi.mock("../../components/layout", () => ({
  PageHeader: ({ title }) => <h1>{title}</h1>,
}));

const dashboard = {
  summary: {
    isolated_lots: 1,
    mrb_pending_ncrs: 1,
    open_claims: 0,
    coq_total_amount: "160.00",
  },
  isolation_queue: [
    {
      isolation: {
        id: 1,
        lot_no: "ISO2601010001",
        batch_no: "B-1",
        qty: "10.0000",
        locked: true,
      },
      ncr: { ncr_no: "NCR2601010001", id: 9 },
    },
  ],
  mrb_pending: [
    {
      id: 9,
      ncr_no: "NCR2601010001",
      source_type: "IQC",
      defect_qty: "10.0000",
    },
  ],
  claims: [],
  coq: {
    total_amount: "160.00",
    total_labor_hours: "2.00",
    by_project: [{ project_id: 3, amount: "160.00", labor_hours: "2.00", entries: 1 }],
  },
};

describe("QualityMrbClaimBridge page", () => {
  beforeEach(() => {
    usePermission.mockReturnValue({
      hasPermission: (code) => code === "quality:manage",
      isLoading: false,
    });
    api.get.mockResolvedValue({ data: dashboard });
    api.post.mockResolvedValue({ data: { replayed: false } });
  });

  it("renders isolation queue and coq stats", async () => {
    render(<QualityMrbClaimBridge />);
    expect(
      await screen.findByText("质检隔离、MRB 评审与索赔联动"),
    ).toBeInTheDocument();
    expect(await screen.findByText("ISO2601010001")).toBeInTheDocument();
    expect(screen.getByText("项目质量失败成本统计")).toBeInTheDocument();
    expect(screen.getByText("NCR2601010001")).toBeInTheDocument();
  });

  it("submits MRB decision for selected NCR", async () => {
    render(<QualityMrbClaimBridge />);
    await screen.findByText("ISO2601010001");
    fireEvent.change(screen.getByDisplayValue("请选择"), {
      target: { value: "9" },
    });
    fireEvent.click(screen.getByText("提交 MRB 决议"));
    await waitFor(() => {
      expect(api.post).toHaveBeenCalledWith(
        "/quality-mrb-claim-bridge/mrb/decisions",
        expect.objectContaining({ ncr_id: 9, disposition: "RETURN_REPLACE" }),
      );
    });
  });

  it("blocks users without quality:manage", () => {
    usePermission.mockReturnValue({
      hasPermission: () => false,
      isLoading: false,
    });
    render(<QualityMrbClaimBridge />);
    expect(
      screen.getByText("当前账号缺少 quality:manage 权限。"),
    ).toBeInTheDocument();
  });
});
