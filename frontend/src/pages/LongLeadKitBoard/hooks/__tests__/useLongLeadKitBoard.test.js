import { renderHook, waitFor, act } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { useLongLeadKitBoard } from "../useLongLeadKitBoard";

vi.mock("../../../../services/api/longLeadKit.js", () => ({
  longLeadKitApi: {
    getBoard: vi.fn(),
    listBottlenecks: vi.fn(),
  },
}));

import { longLeadKitApi } from "../../../../services/api/longLeadKit.js";

describe("useLongLeadKitBoard", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    longLeadKitApi.getBoard.mockResolvedValue({
      data: {
        summary: { project_count: 2, red_projects: 1, yellow_projects: 1, green_projects: 0, bottleneck_count: 1 },
        projects: [{ project_id: 1, traffic_light: "RED", overall_kit_rate: 0.5, long_lead_kit_rate: 0.2 }],
        bottlenecks: [],
      },
    });
    longLeadKitApi.listBottlenecks.mockResolvedValue({
      data: [
        {
          id: 9,
          project_id: 1,
          material_code: "SRV-001",
          traffic_light: "RED",
          shortage_qty: 2,
          delay_days: 5,
        },
      ],
    });
  });

  it("loads board summary and persisted bottlenecks", async () => {
    const { result } = renderHook(() => useLongLeadKitBoard());

    await waitFor(() => expect(result.current.loading).toBe(false));

    expect(longLeadKitApi.getBoard).toHaveBeenCalled();
    expect(result.current.summary?.project_count).toBe(2);
    expect(result.current.projects).toHaveLength(1);
    expect(result.current.bottlenecks[0].material_code).toBe("SRV-001");
  });

  it("reloads when traffic light filter changes", async () => {
    const { result } = renderHook(() => useLongLeadKitBoard());
    await waitFor(() => expect(result.current.loading).toBe(false));

    await act(async () => {
      result.current.setFilters((prev) => ({ ...prev, traffic_light: "RED" }));
    });

    await waitFor(() =>
      expect(longLeadKitApi.getBoard).toHaveBeenCalledWith(
        expect.objectContaining({ traffic_light: "RED", persist: true })
      )
    );
  });
});
