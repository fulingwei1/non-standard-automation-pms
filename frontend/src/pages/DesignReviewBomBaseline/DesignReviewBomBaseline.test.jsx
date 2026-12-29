import { describe, expect, it, vi, beforeEach } from "vitest";
import { render, screen, fireEvent, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import DesignReviewBomBaseline from "./index";
import {
  designReviewGateApi,
  bomBaselineApi,
} from "../../services/api/designReviewBomBaseline";

vi.mock("../../services/api/designReviewBomBaseline", () => ({
  designReviewGateApi: {
    list: vi.fn(),
    signoff: vi.fn(),
    create: vi.fn(),
    submit: vi.fn(),
    gateStatus: vi.fn(),
  },
  bomBaselineApi: {
    list: vi.fn(),
    freeze: vi.fn(),
    diff: vi.fn(),
    validate: vi.fn(),
  },
}));

vi.mock("../../components/layout", () => ({
  PageHeader: ({ title }) => <h1>{title}</h1>,
}));

vi.mock("../../components/project/ModuleReuseBoard", () => ({
  default: () => <div data-testid="reuse-board" />,
}));

function renderPage() {
  return render(
    <MemoryRouter>
      <DesignReviewBomBaseline />
    </MemoryRouter>,
  );
}

describe("DesignReviewBomBaseline workbench", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    designReviewGateApi.list.mockResolvedValue({
      data: {
        items: [
          {
            id: 1,
            review_no: "DRG260101001",
            title: "DDR 会签",
            project_id: 9,
            status: "PENDING",
            can_freeze_bom: false,
            signoffs: [
              {
                id: 11,
                discipline: "MECHANICAL",
                assignee_id: 1,
                conclusion: "PENDING",
              },
              {
                id: 12,
                discipline: "ELECTRICAL",
                assignee_id: 2,
                conclusion: "PASS",
              },
              {
                id: 13,
                discipline: "SOFTWARE",
                assignee_id: 3,
                conclusion: "PASS",
              },
            ],
          },
        ],
        total: 1,
      },
    });
    bomBaselineApi.list.mockResolvedValue({
      data: {
        items: [
          {
            id: 5,
            baseline_no: "BL260101001",
            version: "V1.0",
            bom_no: "BOM-1",
            bom_version: "1.0",
            status: "ACTIVE",
            total_items: 2,
            total_amount: "100.00",
            frozen_at: "2026-12-28T10:00:00",
          },
        ],
        total: 1,
      },
    });
    bomBaselineApi.diff.mockResolvedValue({
      data: {
        from_version: "V1.0",
        to_version: "V1.1",
        added_count: 1,
        removed_count: 0,
        qty_changed_count: 1,
        spec_changed_count: 0,
        amount_delta: "50.00",
        items: [
          {
            change_type: "ADDED",
            material_code: "M-NEW",
            material_name: "新增件",
            qty_delta: "1",
            amount_delta: "50",
            spec_changed: false,
            brand_changed: false,
          },
        ],
      },
    });
  });

  it("renders signoff queue and allows pass action", async () => {
    designReviewGateApi.signoff.mockResolvedValue({ data: {} });
    renderPage();
    expect(screen.getByText("设计评审门禁与 BOM 基线")).toBeInTheDocument();
    await waitFor(() => expect(designReviewGateApi.list).toHaveBeenCalled());
    expect(screen.getByText(/DRG260101001/)).toBeInTheDocument();
    fireEvent.click(screen.getByText("通过"));
    await waitFor(() =>
      expect(designReviewGateApi.signoff).toHaveBeenCalledWith(1, "MECHANICAL", {
        conclusion: "PASS",
        comments: "",
      }),
    );
  });

  it("shows baseline list and runs diff compare", async () => {
    renderPage();
    fireEvent.click(screen.getByText("BOM 基线版本"));
    await waitFor(() => expect(bomBaselineApi.list).toHaveBeenCalled());
    expect(screen.getByText("V1.0")).toBeInTheDocument();

    fireEvent.click(screen.getByText("版本 Diff 对比"));
    const inputs = screen.getAllByRole("textbox");
    fireEvent.change(inputs[0], { target: { value: "5" } });
    fireEvent.change(inputs[1], { target: { value: "6" } });
    fireEvent.click(screen.getByText("对比"));
    await waitFor(() => expect(bomBaselineApi.diff).toHaveBeenCalledWith(5, 6));
    expect(screen.getByText(/新增 1/)).toBeInTheDocument();
    expect(screen.getByText(/M-NEW/)).toBeInTheDocument();
  });
});
