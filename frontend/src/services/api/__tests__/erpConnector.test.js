import { describe, expect, it, beforeEach, afterEach } from "vitest";
import { setupApiTest, teardownApiTest } from "./_test-setup.js";

describe("erpConnectorApi route contracts", () => {
  let mock;

  beforeEach(async () => {
    const setup = await setupApiTest();
    mock = setup.mock;
  });

  afterEach(() => {
    teardownApiTest(mock);
  });

  it("calls dashboard and sync import endpoints", async () => {
    const { erpConnectorApi } = await import("../erpConnector.js");
    mock.onGet("/api/v1/finance/erp-connector/dashboard").reply(200, {
      connector_count: 1,
    });
    mock.onPost("/api/v1/finance/erp-connector/sync/import").reply(200, {
      batch_no: "ERPB1",
    });

    await erpConnectorApi.getDashboard();
    await erpConnectorApi.syncImport({
      connector_type: "GENERIC_CSV",
      document_type: "VOUCHER",
      use_builtin_template: true,
    });

    expect(mock.history.get[0].url).toBe("/finance/erp-connector/dashboard");
    expect(mock.history.post[0].url).toBe("/finance/erp-connector/sync/import");
  });
});
