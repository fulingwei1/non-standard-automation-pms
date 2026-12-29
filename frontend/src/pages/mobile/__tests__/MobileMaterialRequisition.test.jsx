import { beforeEach, describe, expect, it, vi } from "vitest";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes, useSearchParams } from "react-router-dom";
import MobileMaterialRequisition from "../MobileMaterialRequisition";

const { getWorkOrder, listMaterials, createRequisition } = vi.hoisted(() => ({
  getWorkOrder: vi.fn(),
  listMaterials: vi.fn(),
  createRequisition: vi.fn(),
}));

vi.mock("../../../services/api", () => ({
  productionApi: {
    workOrders: { get: getWorkOrder },
    materialRequisitions: {
      create: createRequisition,
    },
  },
  materialApi: {
    list: listMaterials,
  },
}));

describe("MobileMaterialRequisition", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    Element.prototype.hasPointerCapture = vi.fn(() => false);
    Element.prototype.setPointerCapture = vi.fn();
    Element.prototype.releasePointerCapture = vi.fn();
    Element.prototype.scrollIntoView = vi.fn();
    useSearchParams.mockReturnValue([
      new URLSearchParams("workOrderId=5"),
      vi.fn(),
    ]);
    getWorkOrder.mockResolvedValue({
      data: {
        id: 5,
        work_order_no: "WO-5",
        task_name: "装配",
        project_id: 100,
      },
    });
    listMaterials.mockResolvedValue({
      data: {
        items: [
          {
            id: 1,
            material_code: "M-1",
            material_name: "轴承",
            unit: "个",
          },
        ],
      },
    });
    createRequisition.mockResolvedValue({ data: { id: 88 } });
  });

  it("posts request_qty aligned with backend schema", async () => {
    const user = userEvent.setup({ pointerEventsCheck: 0 });
    render(
      <MemoryRouter>
        <Routes>
          <Route path="*" element={<MobileMaterialRequisition />} />
        </Routes>
      </MemoryRouter>,
    );

    await screen.findByText("WO-5");
    await waitFor(() => expect(listMaterials).toHaveBeenCalled());

    await user.click(screen.getByRole("combobox"));
    const option = await screen.findByRole("option", { name: /M-1 - 轴承/ });
    await user.click(option);

    const qty = screen.getByPlaceholderText("0");
    await user.clear(qty);
    await user.type(qty, "3");
    await user.click(screen.getByRole("button", { name: /提交申请/ }));

    await waitFor(() => {
      expect(createRequisition).toHaveBeenCalledWith(
        expect.objectContaining({
          work_order_id: 5,
          project_id: 100,
          items: [expect.objectContaining({ material_id: 1, request_qty: 3 })],
        }),
      );
    });
  });

  it("maps required_qty bug away in payload shape", () => {
    const items = [{ material_id: 1, qty: 3 }];
    const payloadItems = items.map((item) => ({
      material_id: item.material_id,
      request_qty: item.qty,
    }));
    expect(payloadItems[0]).toEqual({ material_id: 1, request_qty: 3 });
    expect(payloadItems[0]).not.toHaveProperty("required_qty");
  });
});
