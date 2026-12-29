import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import SummaryCards from "../SummaryCards";

describe("ShippedGoodsAudit SummaryCards", () => {
  it("renders four summary metrics", () => {
    render(
      <SummaryCards
        summary={{
          shipped_goods_total_amount: 1280000,
          overdue_180_count: 3,
          pending_reply_customers: 2,
          pending_variance_amount: -5000,
        }}
      />,
    );

    expect(screen.getByText("发出商品总金额")).toBeInTheDocument();
    expect(screen.getByText("超180天未验收")).toBeInTheDocument();
    expect(screen.getByText("待回函客户数")).toBeInTheDocument();
    expect(screen.getByText("待审批盘点差异")).toBeInTheDocument();
    expect(screen.getByText("3")).toBeInTheDocument();
    expect(screen.getByText("2")).toBeInTheDocument();
  });
});
