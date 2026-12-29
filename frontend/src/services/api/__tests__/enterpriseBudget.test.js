import { describe, expect, it, beforeEach, afterEach } from "vitest";
import { setupApiTest, teardownApiTest } from "./_test-setup.js";

describe("enterpriseBudgetApi route contracts", () => {
  let mock;

  beforeEach(async () => {
    const setup = await setupApiTest();
    mock = setup.mock;
  });

  afterEach(() => {
    teardownApiTest(mock);
  });

  it("calls enterprise-budget board and plan endpoints", async () => {
    const { enterpriseBudgetApi } = await import("../enterpriseBudget.js");
    mock.onGet("/api/v1/enterprise-budget/board").reply(200, { items: [] });
    mock.onPost("/api/v1/enterprise-budget/plans").reply(201, { id: 1 });

    await enterpriseBudgetApi.getBoard({ fiscal_year: 2026 });
    await enterpriseBudgetApi.createPlan({
      fiscal_year: 2026,
      scope_level: "COMPANY",
      title: "t",
      lines: [],
    });

    expect(mock.history.get[0].url).toBe("/enterprise-budget/board");
    expect(mock.history.post[0].url).toBe("/enterprise-budget/plans");
  });
});
