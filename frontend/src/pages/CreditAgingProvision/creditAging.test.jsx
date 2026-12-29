import { describe, expect, it, vi, beforeEach } from "vitest";
import { render, screen, fireEvent, waitFor } from "@testing-library/react";
import CreditAgingProvision from "./index";
import { creditAgingProvisionApi } from "../../services/api/creditAgingProvision";
import { usePermission } from "../../hooks/usePermission";

vi.mock("../../services/api/creditAgingProvision", () => ({
  creditAgingProvisionApi: {
    listProfiles: vi.fn(),
    upsertProfile: vi.fn(),
    creditCheck: vi.fn(),
    listOverrides: vi.fn(),
    submitOverride: vi.fn(),
    reviewOverride: vi.fn(),
    agingProvision: vi.fn(),
    createWorksheet: vi.fn(),
    exportWorksheetCsv: vi.fn(),
    listCollections: vi.fn(),
    createCollection: vi.fn(),
    exportCollectionsCsv: vi.fn(),
  },
}));

vi.mock("../../hooks/usePermission", () => ({
  usePermission: vi.fn(),
}));

vi.mock("../../components/layout", () => ({
  PageHeader: ({ title }) => <h1>{title}</h1>,
}));

vi.mock("../../components/ui", () => ({
  Button: ({ children, onClick, ...rest }) => (
    <button type="button" onClick={onClick} {...rest}>
      {children}
    </button>
  ),
}));

describe("CreditAgingProvision workspace", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    usePermission.mockReturnValue({
      hasPermission: (code) => code === "finance:read",
      isLoading: false,
    });
    creditAgingProvisionApi.listProfiles.mockResolvedValue({
      data: {
        data: [
          {
            id: 1,
            customer_id: 9,
            customer_name: "示例客户",
            credit_grade: "A",
            credit_limit: 100000,
            occupied_ar: 20000,
            overdue_amount: 0,
            available_limit: 80000,
            traffic_light: "GREEN",
          },
        ],
      },
    });
    creditAgingProvisionApi.listOverrides.mockResolvedValue({
      data: { data: { items: [], total: 0 } },
    });
    creditAgingProvisionApi.agingProvision.mockResolvedValue({
      data: {
        data: {
          total_ar: 1000,
          total_provision: 5,
          aging_buckets: {
            WITHIN_1Y: { label: "1年以内", count: 1, amount: 1000 },
          },
        },
      },
    });
    creditAgingProvisionApi.listCollections.mockResolvedValue({
      data: { data: { items: [], total: 0 } },
    });
  });

  it("renders workspace title and credit profiles", async () => {
    render(<CreditAgingProvision />);
    expect(screen.getByText("客户信用与应收账龄")).toBeInTheDocument();
    await waitFor(() => {
      expect(screen.getByText("示例客户")).toBeInTheDocument();
    });
    expect(screen.getByText("GREEN")).toBeInTheDocument();
  });

  it("switches to aging tab and shows provision totals", async () => {
    render(<CreditAgingProvision />);
    fireEvent.click(screen.getByRole("button", { name: "账龄与坏账" }));
    await waitFor(() => {
      expect(screen.getByText(/应收合计/)).toBeInTheDocument();
    });
    expect(creditAgingProvisionApi.agingProvision).toHaveBeenCalled();
  });

  it("blocks access without finance permission", () => {
    usePermission.mockReturnValue({
      hasPermission: () => false,
      isLoading: false,
    });
    render(<CreditAgingProvision />);
    expect(screen.getByText(/无财务查看权限/)).toBeInTheDocument();
  });
});
