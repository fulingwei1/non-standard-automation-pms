import { describe, it, expect, vi, beforeEach } from "vitest";
import { render, screen, waitFor } from "@testing-library/react";

vi.mock("../../../services/api", () => ({
  ecnApi: {
    listSupplierNotices: vi.fn(),
    listMaterialDispositions: vi.fn(),
    getExecutionChecklist: vi.fn(),
    autoGenerateSupplierNotices: vi.fn(),
    acknowledgeSupplierNotice: vi.fn(),
    initExecutionChecklist: vi.fn(),
    updateChecklistItem: vi.fn(),
    markCommonDefect: vi.fn(),
    findExpandCandidates: vi.fn(),
    batchCreateExpandEcns: vi.fn(),
  },
}));

vi.mock("sonner", () => ({
  toast: {
    success: vi.fn(),
    error: vi.fn(),
  },
}));

import { ecnApi } from "../../../services/api";
import { ECNAdvancedClosedLoopPanel } from "../ECNAdvancedClosedLoopPanel";

describe("ECNAdvancedClosedLoopPanel", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    ecnApi.listSupplierNotices.mockResolvedValue({ data: { items: [] } });
    ecnApi.listMaterialDispositions.mockResolvedValue({ data: { items: [] } });
    ecnApi.getExecutionChecklist.mockResolvedValue({
      data: {
        data: {
          summary: {
            status: "NOT_INITIALIZED",
            message: "未初始化核销清单（兼容老 ECN，不拦截流转）",
            blocking: false,
          },
          items: [],
        },
      },
    });
  });

  it("renders closed-loop sections", async () => {
    render(<ECNAdvancedClosedLoopPanel ecn={{ id: 7, ecn_no: "ECN007" }} />);
    await waitFor(() => {
      expect(ecnApi.listSupplierNotices).toHaveBeenCalledWith(7);
    });
    expect(screen.getByText("Supplier Drawing Acknowledgment")).toBeInTheDocument();
    expect(screen.getByText("WIP / Stock Disposition")).toBeInTheDocument();
    expect(screen.getByText("Execution Checklist")).toBeInTheDocument();
    expect(screen.getByText("Horizontal Expand")).toBeInTheDocument();
  });
});
