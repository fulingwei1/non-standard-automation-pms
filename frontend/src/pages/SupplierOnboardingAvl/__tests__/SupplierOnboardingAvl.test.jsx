import { describe, it, expect, vi, beforeEach } from "vitest";
import { render, screen, waitFor, fireEvent } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import SupplierOnboardingAvl from "../index";
import { supplierOnboardingApi } from "../../../services/api/supplierOnboarding";

vi.mock("../../../services/api/supplierOnboarding", () => ({
  supplierOnboardingApi: {
    listApplications: vi.fn(),
    listSampleReviews: vi.fn(),
    listAvl: vi.fn(),
    createApplication: vi.fn(),
    submitApplication: vi.fn(),
    createSampleReview: vi.fn(),
    recordOpinion: vi.fn(),
    approveAvl: vi.fn(),
    updateAvlStatus: vi.fn(),
  },
}));

vi.mock("../../../components/ui/toast", () => ({
  toast: { success: vi.fn(), error: vi.fn() },
}));

describe("SupplierOnboardingAvl", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    supplierOnboardingApi.listApplications.mockResolvedValue({
      data: {
        items: [
          {
            id: 1,
            company_name: "Acme Parts",
            application_no: "SOA250101001",
            status: "DRAFT",
          },
        ],
      },
    });
    supplierOnboardingApi.listSampleReviews.mockResolvedValue({ data: { items: [] } });
    supplierOnboardingApi.listAvl.mockResolvedValue({
      data: {
        items: [
          {
            id: 9,
            avl_no: "AVL250101001",
            vendor_id: 3,
            status: "APPROVED",
            next_review_date: "2027-01-01",
          },
        ],
      },
    });
  });

  it("renders onboarding queue and switches to AVL tab", async () => {
    render(
      <MemoryRouter>
        <SupplierOnboardingAvl />
      </MemoryRouter>
    );

    await waitFor(() => {
      expect(screen.getByText("Acme Parts")).toBeInTheDocument();
    });
    expect(screen.getByText(/Supplier Onboarding & AVL/i)).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: "AVL Register" }));
    await waitFor(() => {
      expect(screen.getByText("AVL250101001")).toBeInTheDocument();
    });
  });
});
