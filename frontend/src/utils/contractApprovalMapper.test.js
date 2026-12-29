import { describe, expect, it } from "vitest";
import {
  normalizeContractApprovalItem,
  unwrapApprovalList,
} from "./contractApprovalMapper";

describe("contractApprovalMapper", () => {
  it("unwraps ResponseModel pending list", () => {
    const items = unwrapApprovalList({
      data: { code: 200, data: { items: [{ task_id: 11 }], total: 1 } },
    });
    expect(items).toEqual([{ task_id: 11 }]);
  });

  it("binds display fields from backend payload", () => {
    const item = normalizeContractApprovalItem({
      task_id: 21,
      contract_code: "CT-21",
      customer_name: "客户甲",
      contract_amount: 50000,
      initiator_name: "赵六",
      submitted_at: "2026-12-02T10:00:00",
      project_name: "项目甲",
      status: "APPROVED",
      comment: "同意",
      completed_at: "2026-12-03T10:00:00",
    });

    expect(item.id).toBe(21);
    expect(item.task_id).toBe(21);
    expect(item.title).toBe("CT-21");
    expect(item.customerName).toBe("客户甲");
    expect(item.totalAmount).toBe(50000);
    expect(item.submitter).toBe("赵六");
    expect(item.status).toBe("approved");
    expect(item.comments).toBe("同意");
  });
});
