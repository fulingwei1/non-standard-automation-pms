import { describe, it, expect, vi, beforeEach } from "vitest";
import { render, screen, waitFor } from "@testing-library/react";
import SodAccessReviewPage from "./SodAccessReviewPage";

vi.mock("../components/layout", () => ({
  PageHeader: ({ title }) => <div data-testid="page-header">{title}</div>,
}));

vi.mock("../services/api/sodAccessReview", () => ({
  sodAccessReviewApi: {
    listRules: vi.fn().mockResolvedValue({
      items: [
        {
          id: 1,
          rule_code: "SOD_PURCHASE_CREATE_APPROVE",
          rule_name: "采购下单与采购审批互斥",
          severity: "HIGH",
          is_active: true,
        },
      ],
    }),
    listCampaigns: vi.fn().mockResolvedValue({ items: [] }),
    getAdmin2faPolicy: vi.fn().mockResolvedValue({ data: { force_admin_2fa: false } }),
    generateCampaign: vi.fn(),
    exportMatrix: vi.fn(),
    exportAudit: vi.fn(),
    setAdmin2faPolicy: vi.fn(),
  },
}));

describe("SodAccessReviewPage", () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it("renders page and SOD rules", async () => {
    render(<SodAccessReviewPage />);
    expect(screen.getByTestId("sod-access-review-page")).toBeInTheDocument();
    expect(screen.getByTestId("page-header")).toHaveTextContent("SOD 权限复核");
    await waitFor(() => {
      expect(screen.getByText("采购下单与采购审批互斥")).toBeInTheDocument();
    });
    expect(screen.getByTestId("generate-quarterly")).toBeInTheDocument();
    expect(screen.getByTestId("export-matrix")).toBeInTheDocument();
  });
});
