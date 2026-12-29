import { beforeEach, describe, expect, it, vi } from "vitest";
import { render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import PmWorkbench from "../PmWorkbench";

vi.mock("../../../services/api/roleWorkbench", () => ({
  roleWorkbenchApi: {
    listPmProjects: vi.fn(),
    getPmSummary: vi.fn(),
  },
}));

import { roleWorkbenchApi } from "../../../services/api/roleWorkbench";

describe("PmWorkbench", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    roleWorkbenchApi.listPmProjects.mockResolvedValue({
      data: {
        data: {
          items: [
            {
              id: 1,
              project_code: "PJ250101001",
              project_name: "Demo",
            },
          ],
        },
      },
    });
    roleWorkbenchApi.getPmSummary.mockResolvedValue({
      data: {
        data: {
          project: { id: 1, project_code: "PJ250101001", project_name: "Demo" },
          progress: {
            progress_pct: 42,
            stage: "S4",
            health: "H1",
            planned_end_date: "2026-06-01",
            is_delayed: false,
          },
          kit: {
            traffic_light: "GREEN",
            kitting_rate: 88,
            material_status: "齐套",
            shortage_items_count: 0,
            bottlenecks: [],
          },
          risks: { health: "H1", is_delayed: false, items: [] },
          margin: {
            available: true,
            project: {
              risk_level: "GREEN",
              current_margin_rate: 25,
              forecast_margin_rate: 22,
              budget_burn_pct: 40,
            },
          },
          acceptance: {
            total: 0,
            final_status: "—",
            orders: [],
          },
        },
      },
    });
  });

  it("renders title and core tabs", async () => {
    render(
      <MemoryRouter initialEntries={["/workbench/pm?projectId=1"]}>
        <Routes>
          <Route path="/workbench/pm" element={<PmWorkbench />} />
        </Routes>
      </MemoryRouter>,
    );

    expect(screen.getByText("项目经理工作台")).toBeInTheDocument();
    await waitFor(() => {
      expect(roleWorkbenchApi.getPmSummary).toHaveBeenCalled();
    });
    expect(screen.getAllByText("进度").length).toBeGreaterThan(0);
    expect(screen.getByRole("tab", { name: /物料齐套/ })).toBeInTheDocument();
    expect(screen.getByRole("tab", { name: /毛利/ })).toBeInTheDocument();
    expect(screen.getByRole("tab", { name: /验收/ })).toBeInTheDocument();
  });
});
