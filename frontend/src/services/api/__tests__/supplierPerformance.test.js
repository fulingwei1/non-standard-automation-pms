import { describe, it, expect, beforeEach, afterEach, vi } from "vitest";
import { setupApiTest, teardownApiTest } from "./_test-setup.js";

describe("supplierPerformanceApi", () => {
  let mock;
  let supplierPerformanceApi;

  beforeEach(async () => {
    const setup = await setupApiTest();
    mock = setup.mock;

    const module = await import("../supplierPerformance.js");
    supplierPerformanceApi = module.supplierPerformanceApi;

    localStorage.setItem("token", "test-token");
    vi.clearAllMocks();
  });

  afterEach(() => {
    teardownApiTest(mock);
  });

  it("getWeights() requests /supplier-performance/weights", async () => {
    mock.onGet("/api/v1/supplier-performance/weights").reply(200, {
      code: 200,
      data: {},
    });

    const response = await supplierPerformanceApi.getWeights();

    expect(response.status).toBe(200);
    expect(mock.history.get[0].url).toBe("/supplier-performance/weights");
  });

  it("updateWeights() puts /supplier-performance/weights", async () => {
    mock.onPut("/api/v1/supplier-performance/weights").reply(200, {
      code: 200,
      data: {},
    });

    const response = await supplierPerformanceApi.updateWeights({ otd_weight: 40 });

    expect(response.status).toBe(200);
    expect(mock.history.put[0].url).toBe("/supplier-performance/weights");
  });

  it("listProfiles() requests profiles with query params", async () => {
    mock.onGet("/api/v1/supplier-performance/profiles").reply(200, {
      code: 200,
      data: [],
    });

    const response = await supplierPerformanceApi.listProfiles({
      cooperation_status: "ACTIVE",
      related_only: true,
      keyword: "acme",
    });

    expect(response.status).toBe(200);
    expect(mock.history.get[0].url).toBe("/supplier-performance/profiles");
    expect(mock.history.get[0].params).toEqual({
      cooperation_status: "ACTIVE",
      related_only: true,
      keyword: "acme",
    });
  });

  it("updateProfile() puts /supplier-performance/profiles/{vendorId}", async () => {
    mock.onPut("/api/v1/supplier-performance/profiles/12").reply(200, {
      code: 200,
      data: {},
    });

    const response = await supplierPerformanceApi.updateProfile(12, {
      is_related_party: true,
    });

    expect(response.status).toBe(200);
    expect(mock.history.put[0].url).toBe("/supplier-performance/profiles/12");
  });

  it("approve/freeze/blacklist post to profile action URLs", async () => {
    mock.onPost("/api/v1/supplier-performance/profiles/8/approve").reply(200, {
      code: 200,
      data: {},
    });
    mock.onPost("/api/v1/supplier-performance/profiles/8/freeze").reply(200, {
      code: 200,
      data: {},
    });
    mock.onPost("/api/v1/supplier-performance/profiles/8/blacklist").reply(200, {
      code: 200,
      data: {},
    });

    await supplierPerformanceApi.approveProfile(8, { note: "ok" });
    await supplierPerformanceApi.freezeProfile(8, { note: "hold" });
    await supplierPerformanceApi.blacklistProfile(8, { note: "ban" });

    expect(mock.history.post[0].url).toBe("/supplier-performance/profiles/8/approve");
    expect(mock.history.post[1].url).toBe("/supplier-performance/profiles/8/freeze");
    expect(mock.history.post[2].url).toBe(
      "/supplier-performance/profiles/8/blacklist",
    );
  });

  it("getQualificationAlerts() requests qualification-alerts", async () => {
    mock.onGet("/api/v1/supplier-performance/qualification-alerts").reply(200, {
      code: 200,
      data: { items: [] },
    });

    const response = await supplierPerformanceApi.getQualificationAlerts();

    expect(response.status).toBe(200);
    expect(mock.history.get[0].url).toBe(
      "/supplier-performance/qualification-alerts",
    );
  });

  it("evaluate() posts /supplier-performance/evaluate", async () => {
    mock.onPost("/api/v1/supplier-performance/evaluate").reply(200, {
      code: 200,
      data: {},
    });

    const response = await supplierPerformanceApi.evaluate({
      period_type: "MONTH",
      period_key: "2026-12",
    });

    expect(response.status).toBe(200);
    expect(mock.history.post[0].url).toBe("/supplier-performance/evaluate");
  });

  it("getLeaderboard() requests leaderboard with period params", async () => {
    mock.onGet("/api/v1/supplier-performance/leaderboard").reply(200, {
      code: 200,
      data: {},
    });

    const response = await supplierPerformanceApi.getLeaderboard({
      period_type: "MONTH",
      period_key: "2026-12",
    });

    expect(response.status).toBe(200);
    expect(mock.history.get[0].url).toBe("/supplier-performance/leaderboard");
    expect(mock.history.get[0].params).toEqual({
      period_type: "MONTH",
      period_key: "2026-12",
    });
  });

  it("IPO endpoints request concentration, related parties and anomalies", async () => {
    mock.onGet("/api/v1/supplier-performance/ipo/concentration").reply(200, {
      code: 200,
      data: {},
    });
    mock.onGet("/api/v1/supplier-performance/ipo/related-parties").reply(200, {
      code: 200,
      data: {},
    });
    mock.onGet("/api/v1/supplier-performance/ipo/price-anomalies").reply(200, {
      code: 200,
      data: {},
    });

    const params = { period_type: "YEAR", period_key: "2026", top_n: 10 };
    await supplierPerformanceApi.getIpoConcentration(params);
    await supplierPerformanceApi.getIpoRelatedParties({
      period_type: "YEAR",
      period_key: "2026",
    });
    await supplierPerformanceApi.getIpoPriceAnomalies({
      period_type: "YEAR",
      period_key: "2026",
    });

    expect(mock.history.get[0].url).toBe(
      "/supplier-performance/ipo/concentration",
    );
    expect(mock.history.get[1].url).toBe(
      "/supplier-performance/ipo/related-parties",
    );
    expect(mock.history.get[2].url).toBe(
      "/supplier-performance/ipo/price-anomalies",
    );
  });

  it("exportIpoCsv() requests blob export URL", async () => {
    mock.onGet("/api/v1/supplier-performance/ipo/export-csv").reply(200, "csv");

    const response = await supplierPerformanceApi.exportIpoCsv({
      period_type: "YEAR",
      period_key: "2026",
      top_n: 10,
    });

    expect(response.status).toBe(200);
    expect(mock.history.get[0].url).toBe("/supplier-performance/ipo/export-csv");
    expect(mock.history.get[0].responseType).toBe("blob");
  });
});
