import { describe, expect, it, vi } from "vitest";
import { render, screen, fireEvent } from "@testing-library/react";
import { TierCompare } from "./TierCompare";

vi.mock("../../services/presaleLifecycle", () => ({
  lifecycle: {
    comparisonPdf: vi.fn().mockResolvedValue(undefined),
  },
}));

function flowFixture(overrides = {}) {
  return {
    revision: 3,
    status: "COSTED",
    ticket: { id: 12, number: "TK-12" },
    permissions: {
      owner: true,
      price: true,
      cost: true,
      member: true,
    },
    data: {
      config_tiers: {
        selected_tier: "standard",
        tiers: [
          {
            tier_code: "basic",
            tier_label: "降本版",
            total: "100000",
            subtotal: "100000",
            lead_days: 75,
            item_count: 2,
            is_primary: false,
            is_selected: false,
            config_diff: "减配视觉",
            highlights: "性价比",
          },
          {
            tier_code: "standard",
            tier_label: "标配版",
            total: "125000",
            subtotal: "125000",
            lead_days: 90,
            item_count: 3,
            is_primary: true,
            is_selected: true,
            gross_margin: "20.00",
          },
        ],
      },
    },
    ...overrides,
  };
}

describe("TierCompare", () => {
  it("renders side-by-side tier cards and export buttons", () => {
    const run = vi.fn();
    render(<TierCompare flow={flowFixture()} run={run} />);
    expect(screen.getByText("多档配置方案对比")).toBeInTheDocument();
    expect(screen.getByText("降本版")).toBeInTheDocument();
    expect(screen.getByText("标配版")).toBeInTheDocument();
    expect(screen.getByText("导出客户版对比 PDF")).toBeInTheDocument();
    expect(screen.getByText("导出内部评审版对比 PDF")).toBeInTheDocument();
  });

  it("clones a missing premium tier from primary", () => {
    const run = vi.fn();
    render(<TierCompare flow={flowFixture()} run={run} />);
    fireEvent.click(screen.getByText("派生高配版"));
    expect(run).toHaveBeenCalledWith(
      "clone-tier",
      expect.objectContaining({
        source_tier: "standard",
        tier: "premium",
      }),
    );
  });

  it("hides signing selection after engineering review", () => {
    const run = vi.fn();
    render(
      <TierCompare flow={flowFixture({ status: "ENGINEERED" })} run={run} />,
    );
    expect(screen.queryByText("选定签约")).not.toBeInTheDocument();
  });
});
