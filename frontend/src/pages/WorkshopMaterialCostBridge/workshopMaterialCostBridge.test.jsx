import { describe, expect, it, vi, beforeEach } from "vitest";
import { render, screen, fireEvent, waitFor } from "@testing-library/react";
import WorkshopMaterialCostBridge from "./index";
import { api } from "../../services/api/client";

vi.mock("../../services/api/client", () => {
  const api = { get: vi.fn(), post: vi.fn() };
  return { api, default: api };
});

vi.mock("../../components/layout", () => ({
  PageHeader: ({ title, description, actions }) => (
    <div>
      <h1>{title}</h1>
      <p>{description}</p>
      <div>{actions}</div>
    </div>
  ),
}));

const emptyPage = { items: [], total: 0, page: 1, page_size: 20, pages: 0 };

function mockApis() {
  api.get.mockImplementation((path) => {
    if (String(path).includes("/dashboard")) {
      return Promise.resolve({
        data: {
          month: "2026-12",
          net_issue_cost: "1200.00",
          pending_over_issues: 1,
          over_loss_projects: 0,
          pending_post_work_orders: 2,
        },
      });
    }
    if (String(path).includes("/variance")) {
      return Promise.resolve({
        data: {
          rows: [
            {
              project_id: 1,
              project_code: "PJ1",
              project_name: "Demo",
              bom_standard_cost: "1000.00",
              net_issue_cost: "1200.00",
              booked_direct_material: "1200.00",
              loss_rate: "0.2000",
              loss_rate_limit: "0.0500",
              flags: ["OVER_LOSS"],
            },
          ],
          summary: { projects: 1, mismatch: 0, over_loss: 1 },
        },
      });
    }
    if (String(path).includes("/over-issues")) {
      return Promise.resolve({
        data: {
          items: [
            {
              id: 9,
              doc_no: "WO260101001",
              material_code: "M1",
              over_qty: "2",
              reason_code: "REPLENISH",
              status: "PENDING",
            },
          ],
          total: 1,
        },
      });
    }
    if (String(path).includes("/export/ipo")) {
      return Promise.resolve({ data: emptyPage });
    }
    return Promise.resolve({ data: emptyPage });
  });
  api.post.mockResolvedValue({ data: { status: "APPROVED" } });
}

describe("WorkshopMaterialCostBridge", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    mockApis();
  });

  it("renders summary cards and over-issue approve action", async () => {
    render(<WorkshopMaterialCostBridge />);
    await waitFor(() => {
      expect(screen.getByText("本月净领料成本")).toBeInTheDocument();
    });
    expect(screen.getByText("1200.00")).toBeInTheDocument();
    expect(screen.getByText("待审超领单")).toBeInTheDocument();

    fireEvent.click(screen.getByRole("tab", { name: "超领审批" }));
    await waitFor(() => {
      expect(screen.getByText("WO260101001")).toBeInTheDocument();
    });
    fireEvent.click(screen.getByRole("button", { name: "批准" }));
    await waitFor(() => {
      expect(api.post).toHaveBeenCalledWith(
        "/workshop-material-cost/over-issues/9/decide",
        expect.objectContaining({ approve: true }),
      );
    });
  });

  it("can open posting panel and submit", async () => {
    render(<WorkshopMaterialCostBridge />);
    await waitFor(() => {
      expect(screen.getByText("装配完工结转")).toBeInTheDocument();
    });
    fireEvent.click(screen.getByRole("tab", { name: "装配完工结转" }));
    fireEvent.change(screen.getByLabelText("project_id"), {
      target: { value: "11" },
    });
    fireEvent.change(screen.getByLabelText("work_order_id"), {
      target: { value: "22" },
    });
    fireEvent.click(screen.getByRole("button", { name: "结转直接材料成本" }));
    await waitFor(() => {
      expect(api.post).toHaveBeenCalledWith(
        "/workshop-material-cost/postings",
        expect.objectContaining({ project_id: 11, work_order_id: 22 }),
      );
    });
  });
});
