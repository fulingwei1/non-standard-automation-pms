import { describe, expect, it, vi, beforeEach } from "vitest";
import { render, screen, fireEvent, waitFor } from "@testing-library/react";
import CrossProjectTransfer from "./index";
import { api } from "../../services/api/client";
import { usePermission } from "../../hooks/usePermission";

vi.mock("../../services/api/client", () => ({
  api: { get: vi.fn(), post: vi.fn() },
}));
vi.mock("../../hooks/usePermission", () => ({ usePermission: vi.fn() }));
vi.mock("../../components/layout", () => ({
  PageHeader: ({ title }) => <h1>{title}</h1>,
}));

describe("CrossProjectTransfer workbench", () => {
  beforeEach(() => {
    usePermission.mockReturnValue({
      hasPermission: () => true,
      isLoading: false,
    });
    api.get.mockImplementation((url) => {
      if (url.includes("cost-pairs")) {
        return Promise.resolve({
          data: {
            items: [
              {
                transfer_id: 1,
                transfer_no: "CPT-001",
                material_code: "M1",
                amount: "100.00",
                source_cost_amount: "-100.00",
                target_cost_amount: "100.00",
              },
            ],
          },
        });
      }
      if (url.includes("returns")) {
        return Promise.resolve({
          data: {
            items: [
              {
                id: 9,
                return_no: "CPR-001",
                project_id: 2,
                material_code: "M1",
                return_type: "GOOD",
                amount: "50.00",
              },
            ],
          },
        });
      }
      return Promise.resolve({
        data: {
          items: [
            {
              id: 1,
              transfer_no: "CPT-001",
              from_project_id: 1,
              to_project_id: 2,
              material_code: "M1",
              quantity: "3",
              status: "PENDING",
            },
          ],
        },
      });
    });
    api.post.mockResolvedValue({ data: { level: "WARN", message: "可能缺料", available_qty: 5, remaining_after: 2 } });
  });

  it("renders workbench and switches to cost pairs", async () => {
    render(<CrossProjectTransfer />);
    expect(await screen.findByText("跨项目调拨与退料冲回")).toBeInTheDocument();
    expect(await screen.findByText("CPT-001")).toBeInTheDocument();
    fireEvent.click(screen.getByText("双边成本对账单"));
    await waitFor(() => {
      expect(screen.getByText("-100.00")).toBeInTheDocument();
      expect(screen.getAllByText("100.00").length).toBeGreaterThan(0);
    });
  });

  it("shows impact preview after blur", async () => {
    render(<CrossProjectTransfer />);
    const inputs = await screen.findAllByRole("textbox");
    fireEvent.change(inputs[0], { target: { value: "1" } });
    fireEvent.change(inputs[2], { target: { value: "10" } });
    fireEvent.change(inputs[3], { target: { value: "2" } });
    fireEvent.blur(inputs[3]);
    await waitFor(() => {
      expect(api.post).toHaveBeenCalled();
    });
  });
});
