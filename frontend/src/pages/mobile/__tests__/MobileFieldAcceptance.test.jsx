/**
 * MobileFieldAcceptance 单元测试
 * 覆盖：列表加载、缺签署件高亮、签署件表单提交
 */
import { describe, it, expect, vi, beforeEach } from "vitest";
import { render, screen, waitFor, fireEvent } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import MobileFieldAcceptance from "../MobileFieldAcceptance";
import { acceptanceApi, projectApi } from "../../../services/api";

vi.mock("../../../services/api", () => ({
  acceptanceApi: {
    orders: {
      list: vi.fn(),
      get: vi.fn(),
      getItems: vi.fn(),
      updateItem: vi.fn(),
      complete: vi.fn(),
    },
    issues: {
      create: vi.fn(),
    },
    signOff: vi.fn(),
  },
  projectApi: {
    list: vi.fn(),
  },
}));

describe("MobileFieldAcceptance", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    projectApi.list.mockResolvedValue({
      data: { items: [{ id: 7, project_name: "现场调试项目" }] },
    });
    acceptanceApi.orders.list.mockResolvedValue({
      data: {
        items: [
          {
            id: 11,
            order_no: "ACC-FINAL-001",
            acceptance_type: "FINAL",
            status: "COMPLETED",
            pending_signed_document: true,
            is_officially_completed: false,
            machine_name: "EOL-01",
          },
        ],
      },
    });
    acceptanceApi.orders.get.mockResolvedValue({
      data: {
        id: 11,
        order_no: "ACC-FINAL-001",
        acceptance_type: "FINAL",
        status: "COMPLETED",
        pending_signed_document: true,
        is_officially_completed: false,
        overall_result: "PASSED",
      },
    });
    acceptanceApi.orders.getItems.mockResolvedValue({
      data: {
        items: [{ id: 101, item_name: "功能联调", result_status: "PENDING" }],
      },
    });
    acceptanceApi.signOff.mockResolvedValue({ data: { id: 11 } });
  });

  it("loads project acceptance orders and highlights missing signed evidence", async () => {
    render(
      <MemoryRouter>
        <MobileFieldAcceptance />
      </MemoryRouter>,
    );

    await waitFor(() => {
      expect(acceptanceApi.orders.list).toHaveBeenCalled();
    });

    expect(await screen.findByText("现场调试与验收")).toBeInTheDocument();
    expect(await screen.findByText("ACC-FINAL-001")).toBeInTheDocument();
    expect(screen.getAllByText(/缺客户签署件|缺少有效客户签署件/).length).toBeGreaterThan(0);
  });

  it("submits signed evidence with required metadata via FormData", async () => {
    render(
      <MemoryRouter>
        <MobileFieldAcceptance />
      </MemoryRouter>,
    );

    await screen.findByText("ACC-FINAL-001");

    const fileInput = document.querySelector('input[type="file"]');
    const file = new File(["signed"], "signed.jpg", { type: "image/jpeg" });
    fireEvent.change(fileInput, { target: { files: [file] } });

    fireEvent.click(screen.getByRole("button", { name: /提交签署件/ }));

    await waitFor(() => {
      expect(acceptanceApi.signOff).toHaveBeenCalled();
    });

    const [, formData] = acceptanceApi.signOff.mock.calls[0];
    expect(formData).toBeInstanceOf(FormData);
    expect(formData.get("evidence_type")).toBe("FINAL_REPORT");
    expect(formData.get("seal_type")).toBe("CUSTOMER_OFFICIAL");
    expect(formData.get("customer_signed_at")).toBeTruthy();
    expect(formData.get("file")).toBeTruthy();
  });
});
