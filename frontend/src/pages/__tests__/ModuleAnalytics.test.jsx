import { describe, expect, it, vi, beforeEach } from "vitest";
import { render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import ModuleAnalytics from "../ModuleAnalytics";

const get = vi.fn();

vi.mock("../../services/api", () => ({
  default: {
    get: (...args) => get(...args),
  },
}));

describe("ModuleAnalytics", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    get.mockImplementation((url) => {
      if (url.includes("/analytics/overview")) {
        return Promise.resolve({
          data: {
            data: {
              asset_inventory: {
                published_module_count: 12,
                active_version_count: 18,
                pending_candidate_count: 3,
                active_reuse_rate: 0.42,
              },
              high_reuse_threshold: 0.4,
            },
          },
        });
      }
      if (url.includes("/analytics/reuse-comparison")) {
        return Promise.resolve({
          data: {
            data: {
              threshold: 0.4,
              high_reuse_project_count: 2,
              low_reuse_project_count: 3,
              high_reuse: {
                avg_gross_margin_rate: 0.35,
                avg_ecn_count: 1.2,
                avg_design_hours: 80,
                avg_debug_hours: 40,
                on_time_rate: 0.9,
              },
              low_reuse: {
                avg_gross_margin_rate: 0.18,
                avg_ecn_count: 4.5,
                avg_design_hours: 140,
                avg_debug_hours: 90,
                on_time_rate: 0.55,
              },
            },
          },
        });
      }
      if (url.includes("/analytics/rankings")) {
        return Promise.resolve({
          data: {
            data: {
              red_list: [
                {
                  module_id: 1,
                  module_name: "上料模组",
                  reuse_project_count: 8,
                  coverage_amount: 1200000,
                  fault_rate: 0.05,
                },
              ],
              black_list: [
                {
                  module_id: 2,
                  module_name: "高危模组",
                  fault_count: 3,
                  ecn_count: 2,
                  pre_acceptance_loss: 15000,
                  post_acceptance_loss: 8000,
                  needs_upgrade: true,
                },
              ],
            },
          },
        });
      }
      if (url.includes("/incentive/leaderboard")) {
        return Promise.resolve({
          data: {
            data: {
              items: [
                {
                  rank: 1,
                  engineer_id: 7,
                  engineer_name: "张工",
                  total_points: 120,
                  entry_count: 5,
                },
              ],
            },
          },
        });
      }
      return Promise.resolve({ data: { data: {} } });
    });
  });

  it("renders KPI cards, rankings and leaderboard", async () => {
    render(
      <MemoryRouter>
        <ModuleAnalytics />
      </MemoryRouter>
    );

    await waitFor(() => {
      expect(screen.getByText("模块复用与知识资产看板")).toBeInTheDocument();
    });
    expect(screen.getByText("已发布标准模块")).toBeInTheDocument();
    expect(screen.getByText("12")).toBeInTheDocument();
    expect(screen.getByText("复用明星红榜")).toBeInTheDocument();
    expect(screen.getByText("上料模组")).toBeInTheDocument();
    expect(screen.getByText("高危模组")).toBeInTheDocument();
    expect(screen.getByText("张工")).toBeInTheDocument();
    expect(screen.getByText("导出积分 CSV")).toBeInTheDocument();
  });
});
