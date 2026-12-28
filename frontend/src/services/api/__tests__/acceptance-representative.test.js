import { beforeEach, describe, expect, it, vi } from "vitest";

vi.mock("../client.js", () => ({
  api: {
    get: vi.fn(),
    post: vi.fn(),
    put: vi.fn(),
  },
}));

import { api } from "../client.js";
import { acceptanceApi } from "../acceptance.js";

describe("acceptanceApi.create representative fields", () => {
  beforeEach(() => {
    api.post.mockReset();
    api.post.mockResolvedValue({ data: { id: 1 } });
  });

  it("forwards customer_representative and our_representative", async () => {
    await acceptanceApi.create({
      project_id: "12",
      machine_id: "3",
      acceptance_type: "FAT",
      template_id: 9,
      scheduled_date: "2026-03-01",
      location: "车间",
      customer_representative: "张工",
      our_representative: "李工",
      title: "ignored-by-backend-mapper",
    });

    expect(api.post).toHaveBeenCalledWith("/acceptance-orders", {
      project_id: 12,
      machine_id: 3,
      acceptance_type: "FAT",
      template_id: 9,
      planned_date: "2026-03-01",
      location: "车间",
      customer_representative: "张工",
      our_representative: "李工",
    });
  });
});
