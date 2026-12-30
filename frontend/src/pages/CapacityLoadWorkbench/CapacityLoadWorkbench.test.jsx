import { describe, it, expect, vi, beforeEach } from "vitest";
import { render, screen, waitFor } from "@testing-library/react";
import CapacityLoadWorkbench from "./index";

vi.mock("../../hooks/usePermission", () => ({
  usePermission: () => ({
    hasPermission: () => true,
    isLoading: false,
  }),
}));

vi.mock("../../services/api/capacityLoad", () => ({
  capacityLoadApi: {
    getDisciplines: vi.fn(async () => ({
      data: {
        items: [{ code: "ELECTRICAL", label: "电气" }],
        thresholds: { green_max: 0.85, yellow_max: 1 },
      },
    })),
    getHeatmap: vi.fn(async () => ({
      data: {
        weeks: ["2026-12-28"],
        engineers: [
          {
            engineer_id: 1,
            engineer_name: "Alice",
            discipline: "ELECTRICAL",
            discipline_label: "电气",
            weeks: [
              {
                week_start: "2026-12-28",
                available_hours: 40,
                planned_hours: 20,
                load_rate: 0.5,
                load_level: "GREEN",
              },
            ],
          },
        ],
        bottlenecks: [],
      },
    })),
    listConflicts: vi.fn(async () => ({ data: { items: [] } })),
    listStaffing: vi.fn(async () => ({ data: { items: [] } })),
    detectConflicts: vi.fn(),
    runWhatIf: vi.fn(),
    createStaffing: vi.fn(),
    approveStaffing: vi.fn(),
  },
}));

describe("CapacityLoadWorkbench", () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it("renders heatmap workbench", async () => {
    render(<CapacityLoadWorkbench />);
    await waitFor(() => {
      expect(screen.getByText("Engineer Capacity Load Workbench")).toBeTruthy();
    });
    expect(screen.getByText("Alice")).toBeTruthy();
    expect(screen.getByText("50%")).toBeTruthy();
  });
});
