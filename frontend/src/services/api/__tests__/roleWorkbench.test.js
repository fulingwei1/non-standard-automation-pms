import { beforeEach, describe, expect, it, vi } from "vitest";
import { roleWorkbenchApi } from "../roleWorkbench";

vi.mock("../client.js", () => ({
  default: {
    get: vi.fn(),
    post: vi.fn(),
  },
}));

import api from "../client.js";

describe("roleWorkbenchApi", () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it("lists PM projects", async () => {
    api.get.mockResolvedValue({ data: { data: { items: [] } } });
    await roleWorkbenchApi.listPmProjects();
    expect(api.get).toHaveBeenCalledWith("/role-workbench/pm/projects", {
      params: {},
    });
  });

  it("loads PM summary", async () => {
    api.get.mockResolvedValue({ data: { data: {} } });
    await roleWorkbenchApi.getPmSummary(12);
    expect(api.get).toHaveBeenCalledWith(
      "/role-workbench/pm/projects/12/summary",
      { params: {} },
    );
  });

  it("copies yesterday timesheet", async () => {
    api.post.mockResolvedValue({ data: { data: { copied: 1 } } });
    await roleWorkbenchApi.copyYesterdayTimesheet();
    expect(api.post).toHaveBeenCalledWith(
      "/role-workbench/engineer/timesheet/copy-yesterday",
    );
  });

  it("reports hours from task", async () => {
    api.post.mockResolvedValue({ data: { data: {} } });
    await roleWorkbenchApi.reportHoursFromTask({ task_id: 3, hours: 4 });
    expect(api.post).toHaveBeenCalledWith(
      "/role-workbench/engineer/timesheet/from-task",
      { task_id: 3, hours: 4 },
    );
  });

  it("loads executive overview", async () => {
    api.get.mockResolvedValue({ data: { data: {} } });
    await roleWorkbenchApi.getExecutiveOverview({ limit: 10 });
    expect(api.get).toHaveBeenCalledWith("/role-workbench/executive/overview", {
      params: { limit: 10 },
    });
  });
});
