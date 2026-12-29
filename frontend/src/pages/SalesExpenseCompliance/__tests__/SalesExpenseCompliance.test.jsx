import { describe, expect, it, vi, beforeEach } from "vitest";
import { render, screen, fireEvent, waitFor } from "@testing-library/react";
import SalesExpenseCompliance from "../index";
import { salesExpenseComplianceApi } from "../../../services/api/salesExpenseCompliance";

vi.mock("../../../services/api/salesExpenseCompliance", () => ({
  salesExpenseComplianceApi: {
    listClaims: vi.fn(),
    getSummary: vi.fn(),
    getRedlineQueue: vi.fn(),
    createClaim: vi.fn(),
    submitClaim: vi.fn(),
    approveClaim: vi.fn(),
    exportIpoCsv: vi.fn(),
  },
}));

vi.mock("../../../components/layout", () => ({
  PageHeader: ({ title, actions }) => (
    <div>
      <h1>{title}</h1>
      {actions}
    </div>
  ),
}));

describe("SalesExpenseCompliance page", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    salesExpenseComplianceApi.listClaims.mockResolvedValue({
      data: {
        items: [
          {
            id: 1,
            claim_no: "SEC-260101-001",
            expense_type: "TRAVEL",
            amount: "200.00",
            project_code: "PJ001",
            customer_name: "ACME",
            status: "DRAFT",
            has_redline: false,
          },
        ],
        total: 1,
      },
    });
    salesExpenseComplianceApi.getSummary.mockResolvedValue({
      data: {
        period: "2026-12-01~2026-12-31",
        total_amount: "200.00",
        claim_count: 1,
        redline_count: 0,
        by_type: [],
        groups: [],
        alerts: [],
      },
    });
    salesExpenseComplianceApi.getRedlineQueue.mockResolvedValue({
      data: { items: [], total: 0 },
    });
  });

  it("renders workbench and loads claims", async () => {
    render(<SalesExpenseCompliance />);
    expect(screen.getByText("Sales Expense Compliance")).toBeInTheDocument();
    await waitFor(() => {
      expect(screen.getByText("SEC-260101-001")).toBeInTheDocument();
    });
    expect(salesExpenseComplianceApi.listClaims).toHaveBeenCalled();
  });

  it("creates a claim from the form", async () => {
    salesExpenseComplianceApi.createClaim.mockResolvedValue({ data: { id: 2 } });
    render(<SalesExpenseCompliance />);
    await waitFor(() => screen.getByText("SEC-260101-001"));

    fireEvent.change(screen.getByPlaceholderText("0.00"), {
      target: { value: "150.00" },
    });
    fireEvent.change(screen.getByPlaceholderText("Required if no customer"), {
      target: { value: "11" },
    });
    fireEvent.click(screen.getByText("Create claim"));

    await waitFor(() => {
      expect(salesExpenseComplianceApi.createClaim).toHaveBeenCalled();
    });
  });

  it("exports IPO CSV", async () => {
    salesExpenseComplianceApi.exportIpoCsv.mockResolvedValue({
      data: new Blob(["claim_no\nSEC-1"], { type: "text/csv" }),
    });
    const createObjectURL = vi.fn(() => "blob:mock");
    const revokeObjectURL = vi.fn();
    global.URL.createObjectURL = createObjectURL;
    global.URL.revokeObjectURL = revokeObjectURL;

    render(<SalesExpenseCompliance />);
    await waitFor(() => screen.getByText("SEC-260101-001"));
    fireEvent.click(screen.getByText("Export IPO CSV"));
    await waitFor(() => {
      expect(salesExpenseComplianceApi.exportIpoCsv).toHaveBeenCalled();
    });
  });
});
