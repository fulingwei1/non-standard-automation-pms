import { describe, expect, it, vi, beforeEach } from "vitest";
import { render, screen, fireEvent, waitFor } from "@testing-library/react";
import SlowMovingReuseAlertModal from "./SlowMovingReuseAlertModal";
import SlowMovingReuseBanner from "./SlowMovingReuseBanner";

vi.mock("../../services/api/inventoryAgingImpairment", () => ({
  inventoryAgingImpairmentApi: {
    reserveReuse: vi.fn(),
    skipJustification: vi.fn(),
  },
}));

import { inventoryAgingImpairmentApi as invApi } from "../../services/api/inventoryAgingImpairment";

const candidates = [
  {
    stock_id: 11,
    material_id: 1,
    material_code: "M-OLD",
    material_name: "轴承",
    available_qty: "5",
    reusable_qty: "5",
    aging_days: 800,
    aging_bucket_label: "2年以上",
    location: "WH-A",
    batch_number: "B1",
    estimated_savings: "500.00",
    match_type: "EXACT",
    suggested_action_label: "优先领用",
  },
];

describe("SlowMovingReuseBanner", () => {
  it("无候选时不渲染", () => {
    const { container } = render(<SlowMovingReuseBanner candidates={[]} />);
    expect(container.firstChild).toBeNull();
  });

  it("展示可省金额与处理入口", () => {
    const onOpen = vi.fn();
    render(
      <SlowMovingReuseBanner candidates={candidates} onOpen={onOpen} />,
    );
    expect(screen.getByText(/仓库已有可用呆滞料/)).toBeInTheDocument();
    fireEvent.click(screen.getByText("查看并处理"));
    expect(onOpen).toHaveBeenCalled();
  });
});

describe("SlowMovingReuseAlertModal", () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it("未填跳过理由时禁止继续新购", async () => {
    render(
      <SlowMovingReuseAlertModal
        open
        onOpenChange={() => {}}
        candidates={candidates}
        sourceType="purchase_request"
      />,
    );
    fireEvent.click(screen.getByText(/仍需新购/));
    const submit = screen.getByText("提交原因并继续新购");
    expect(submit).toBeDisabled();
    expect(invApi.skipJustification).not.toHaveBeenCalled();
  });

  it("一键预留调用 reserveReuse", async () => {
    invApi.reserveReuse.mockResolvedValue({
      data: { id: 9, saved_amount: "500.00" },
    });
    const onReserved = vi.fn();
    render(
      <SlowMovingReuseAlertModal
        open
        onOpenChange={() => {}}
        candidates={candidates}
        sourceType="purchase_request"
        onReserved={onReserved}
      />,
    );
    fireEvent.click(screen.getByText("确认预留并计入降本"));
    await waitFor(() => {
      expect(invApi.reserveReuse).toHaveBeenCalled();
      expect(onReserved).toHaveBeenCalled();
    });
  });

  it("填写原因后可跳过复用", async () => {
    invApi.skipJustification.mockResolvedValue({
      data: { id: 3, reason_code: "CUSTOMER_BRAND" },
    });
    const onSkipped = vi.fn();
    render(
      <SlowMovingReuseAlertModal
        open
        onOpenChange={() => {}}
        candidates={candidates}
        sourceType="bom"
        onSkipped={onSkipped}
      />,
    );
    fireEvent.click(screen.getByText(/仍需新购/));
    fireEvent.change(screen.getByPlaceholderText(/说明为何无法复用/), {
      target: { value: "客户指定品牌 SKF" },
    });
    fireEvent.click(screen.getByText("提交原因并继续新购"));
    await waitFor(() => {
      expect(invApi.skipJustification).toHaveBeenCalled();
      expect(onSkipped).toHaveBeenCalled();
    });
  });
});
