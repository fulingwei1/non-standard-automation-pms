import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

import LedgerTab from "../LedgerTab";

describe("ShippedGoodsAudit LedgerTab", () => {
  it("renders ledger rows and triggers create", async () => {
    const onCreate = vi.fn().mockResolvedValue(undefined);
    const onRefresh = vi.fn().mockResolvedValue(undefined);

    render(
      <LedgerTab
        ledgers={[
          {
            id: 1,
            ledger_no: "SGL202612280001",
            equipment_name: "EOL机",
            customer_name: "客户A",
            book_amount: 1000,
            status: "OVERDUE",
            overdue_level: "D180",
            site_address: "一厂",
            site_keeper: "王五",
            ship_date: "2026-01-01",
          },
        ]}
        onCreate={onCreate}
        onRefresh={onRefresh}
      />,
    );

    expect(screen.getByText("SGL202612280001")).toBeInTheDocument();
    expect(screen.getByText("EOL机")).toBeInTheDocument();
    expect(screen.getByText("D180")).toBeInTheDocument();

    fireEvent.change(screen.getByPlaceholderText("设备名称"), {
      target: { value: "新设备" },
    });
    fireEvent.change(screen.getByPlaceholderText("客户名称"), {
      target: { value: "新客户" },
    });
    const dateInput = document.querySelector('input[type="date"]');
    fireEvent.change(dateInput, { target: { value: "2026-06-01" } });
    fireEvent.click(screen.getByRole("button", { name: /登记台账/ }));

    await waitFor(() => {
      expect(onCreate).toHaveBeenCalledWith(
        expect.objectContaining({
          equipment_name: "新设备",
          customer_name: "新客户",
          ship_date: "2026-06-01",
        }),
      );
    });
  });
});
