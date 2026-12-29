import { describe, expect, it } from "vitest";
import {
  normalizeContractHistoryItem,
  normalizeCustomer360,
  normalizeQuoteHistoryItem,
} from "./customer360Mapper";

describe("customer360Mapper", () => {
  it("flattens basic_info snake_case fields", () => {
    const customer = normalizeCustomer360({
      basic_info: {
        customer_name: "华东客户",
        contact_person: "王工",
        contact_phone: "13800000000",
      },
      quotes: [],
      contracts: [],
    });

    expect(customer.customer_name).toBe("华东客户");
    expect(customer.contact_person).toBe("王工");
    expect(customer.contact_phone).toBe("13800000000");
  });

  it("maps quote and contract history fields", () => {
    expect(
      normalizeQuoteHistoryItem({
        quote_id: 3,
        quote_code: "QT-003",
        total_price: 12000,
        valid_until: "2026-12-31",
      }),
    ).toMatchObject({
      quote_id: 3,
      quote_code: "QT-003",
      total_price: 12000,
      valid_until: "2026-12-31",
    });

    expect(
      normalizeContractHistoryItem({
        contract_id: 8,
        contract_code: "CT-008",
        contract_amount: 88000,
        signed_date: "2026-10-01",
      }),
    ).toMatchObject({
      contract_id: 8,
      contract_code: "CT-008",
      contract_amount: 88000,
      signed_date: "2026-10-01",
    });
  });
});
