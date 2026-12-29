/**
 * rdTaxLedger API 契约测试
 */

import { describe, it, expect, beforeEach, afterEach, vi } from "vitest";
import { setupApiTest, teardownApiTest } from "./_test-setup.js";

describe("rdTaxLedgerApi", () => {
  let mock;
  let rdTaxLedgerApi;

  beforeEach(async () => {
    const setup = await setupApiTest();
    mock = setup.mock;
    const mod = await import("../rdTaxLedger.js");
    rdTaxLedgerApi = mod.rdTaxLedgerApi;
    vi.clearAllMocks();
  });

  afterEach(() => {
    teardownApiTest(mock);
  });

  it("getDashboard() 应请求看板接口", async () => {
    mock.onGet("/api/v1/rd-tax-ledger/dashboard").reply(200, {
      project_total: 3,
      mix_warning_count: 1,
    });
    const res = await rdTaxLedgerApi.getDashboard({ year: 2026 });
    expect(res.status).toBe(200);
    expect(res.data.project_total).toBe(3);
  });

  it("listProjects() 应请求立项列表", async () => {
    mock.onGet("/api/v1/rd-tax-ledger/projects").reply(200, {
      items: [{ id: 1, initiation_no: "RDTAX001" }],
      total: 1,
    });
    const res = await rdTaxLedgerApi.listProjects({ page: 1 });
    expect(res.status).toBe(200);
    expect(res.data.items).toHaveLength(1);
  });

  it("previewLedger() 应请求辅助账预览", async () => {
    mock.onGet("/api/v1/rd-tax-ledger/auxiliary-ledger/preview").reply(200, {
      fiscal_year: 2026,
      projects: [],
      grand_total_amount: 0,
    });
    const res = await rdTaxLedgerApi.previewLedger({ fiscal_year: 2026 });
    expect(res.status).toBe(200);
    expect(res.data.fiscal_year).toBe(2026);
  });

  it("exportLedger() 应以 blob 导出", async () => {
    mock.onGet("/api/v1/rd-tax-ledger/auxiliary-ledger/export").reply(200, "csvdata");
    const res = await rdTaxLedgerApi.exportLedger({
      fiscal_year: 2026,
      format: "csv",
    });
    expect(res.status).toBe(200);
  });

  it("upsertPersonnelHours() 应提交工时占比", async () => {
    mock.onPost("/api/v1/rd-tax-ledger/personnel-hours").reply(201, {
      id: 1,
      rd_ratio: 50,
      is_full_time: true,
    });
    const res = await rdTaxLedgerApi.upsertPersonnelHours({
      user_id: 1,
      employee_name: "Li",
      year: 2026,
      month: 0,
      rd_hours: 800,
      total_hours: 1600,
    });
    expect(res.status).toBe(201);
    expect(res.data.is_full_time).toBe(true);
  });
});
