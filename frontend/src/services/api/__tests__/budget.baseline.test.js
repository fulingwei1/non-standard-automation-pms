import { describe, it, expect, vi, beforeEach } from "vitest";

vi.mock("../client.js", () => ({
  api: {
    get: vi.fn(),
    put: vi.fn(),
    post: vi.fn(),
  },
}));

import { api } from "../client.js";
import { budgetApi } from "../budget.js";

describe("budgetApi initiation baseline", () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it("loads presale snapshot and initiation budget", async () => {
    api.get.mockResolvedValueOnce({ data: { id: 1 } });
    api.get.mockResolvedValueOnce({ data: { id: 2 } });
    await budgetApi.getPresaleSnapshot(9);
    await budgetApi.getInitiationBudget(9);
    expect(api.get).toHaveBeenCalledWith(
      "/budgets/projects/9/presale-snapshot",
    );
    expect(api.get).toHaveBeenCalledWith(
      "/budgets/projects/9/initiation-budget",
    );
  });

  it("adjusts and locks initiation baseline", async () => {
    api.put.mockResolvedValueOnce({ data: { ok: true } });
    api.post.mockResolvedValueOnce({ data: { locked: true } });
    await budgetApi.adjustInitiation(3, {
      items: [{ cost_category: "MATERIAL", budget_amount: "100" }],
    });
    await budgetApi.lockInitiation(3, { note: "lock" });
    expect(api.put).toHaveBeenCalledWith("/budgets/3/initiation-adjust", {
      items: [{ cost_category: "MATERIAL", budget_amount: "100" }],
    });
    expect(api.post).toHaveBeenCalledWith("/budgets/3/lock-initiation", {
      note: "lock",
    });
  });
});
