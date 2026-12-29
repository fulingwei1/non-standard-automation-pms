import { describe, it, expect, vi, beforeEach } from "vitest";
import { render, screen, waitFor, fireEvent } from "@testing-library/react";

vi.mock("../../../services/api", () => ({
  ecnApi: {
    getLinkedImpact: vi.fn(),
    listCustomerVisas: vi.fn(),
    assessLinkedImpact: vi.fn(),
    exportLinkedImpact: vi.fn(),
    syncLinkedImpactMilestones: vi.fn(),
    createCustomerVisa: vi.fn(),
    listVariationOrders: vi.fn(),
    createVariationOrder: vi.fn(),
    transitionVariationOrder: vi.fn(),
  },
}));

vi.mock("sonner", () => ({
  toast: {
    success: vi.fn(),
    error: vi.fn(),
  },
}));

import { ecnApi } from "../../../services/api";
import { ECNLinkedImpactPanel } from "../ECNLinkedImpactPanel";

describe("ECNLinkedImpactPanel", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    ecnApi.getLinkedImpact.mockResolvedValue({
      data: {
        data: {
          assessment_id: 1,
          requires_escalation: true,
          escalation_reasons: ["净成本增加超过阈值"],
          claimable_to_customer: true,
          change_origin_label: "客户需求变更",
          impact_summary: "净成本变化 ¥12000",
          cost: {
            net_cost_change: 12000,
            added_material_cost: 8000,
            deducted_material_cost: 0,
            rework_cost: 1500,
            obsolete_cost: 2500,
            margin_impact_pct: -1.2,
          },
          schedule: {
            schedule_impact_days: 8,
            critical_path_affected: true,
            affected_milestones: [{ milestone_id: 1 }],
          },
          obsolete: {
            item_count: 1,
            total_cost: 2500,
            items: [
              {
                material_code: "M001",
                material_name: "轴承",
                received_qty: 2,
                in_transit_qty: 1,
                obsolete_quantity: 3,
                obsolete_cost: 2500,
                disposition_suggestion_label: "退供应商",
              },
            ],
          },
        },
      },
    });
    ecnApi.listCustomerVisas.mockResolvedValue({
      data: { data: { items: [] } },
    });
    ecnApi.listVariationOrders.mockResolvedValue({
      data: { data: { items: [] } },
    });
    ecnApi.assessLinkedImpact.mockResolvedValue({
      data: {
        data: {
          requires_escalation: false,
          cost: { net_cost_change: 100 },
          schedule: { schedule_impact_days: 0, affected_milestones: [] },
          obsolete: { item_count: 0, total_cost: 0, items: [] },
        },
      },
    });
  });

  it("renders triple impact cards and disposition list", async () => {
    render(<ECNLinkedImpactPanel ecn={{ id: 11, ecn_no: "ECN001" }} />);

    await waitFor(() => {
      expect(screen.getByText("成本变化")).toBeInTheDocument();
    });
    expect(screen.getByText("交期影响")).toBeInTheDocument();
    expect(screen.getByText("呆滞料风险")).toBeInTheDocument();
    expect(screen.getByText(/退供应商/)).toBeInTheDocument();
    expect(screen.getByText(/已触发升级审批/)).toBeInTheDocument();
  });

  it("triggers one-click assessment", async () => {
    render(<ECNLinkedImpactPanel ecn={{ id: 11, ecn_no: "ECN001" }} />);
    await waitFor(() => {
      expect(screen.getByText("一键影响测算")).toBeInTheDocument();
    });
    fireEvent.click(screen.getByText("一键影响测算"));
    await waitFor(() => {
      expect(ecnApi.assessLinkedImpact).toHaveBeenCalledWith(
        11,
        expect.objectContaining({
          change_origin: "CUSTOMER_REQUIREMENT",
          persist: true,
        })
      );
    });
  });
});
