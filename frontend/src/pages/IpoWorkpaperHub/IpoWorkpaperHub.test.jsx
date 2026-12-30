import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";

import IpoWorkpaperHub from "./index";
import { ipoWorkpaperHubApi } from "../../services/api/ipoWorkpaperHub";

vi.mock("../../hooks/usePermission", () => ({
  usePermission: () => ({
    hasPermission: () => true,
    isLoading: false,
  }),
}));

vi.mock("../../hooks/useDeployMode", () => ({
  useDeployMode: () => ({
    isIpoStandalone: true,
    brandName: "IPO",
    config: {},
  }),
}));

vi.mock("react-router-dom", async () => {
  const actual = await vi.importActual("react-router-dom");
  return {
    ...actual,
    Link: ({ to, children, ...props }) => (
      <a href={to} {...props}>
        {children}
      </a>
    ),
  };
});

vi.mock("../../services/api/ipoWorkpaperHub", () => ({
  ipoWorkpaperHubApi: {
    getDashboard: vi.fn(),
    listFindings: vi.fn(),
    exportPackage: vi.fn(),
    assignFinding: vi.fn(),
    resolveFinding: vi.fn(),
    closeFinding: vi.fn(),
  },
}));

describe("IpoWorkpaperHub", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    ipoWorkpaperHubApi.getDashboard.mockResolvedValue({
      data: {
        data: {
          report_period: "2026-Q4",
          total_redlights: 2,
          open_findings: 1,
          cycles: [
            { key: "REVENUE", name: "收入循环", health_score: 90, issue_count: 0, table_count: 5 },
            { key: "COST", name: "成本循环", health_score: 70, issue_count: 2, table_count: 4 },
            { key: "INVENTORY", name: "存货循环", health_score: 85, issue_count: 1, table_count: 3 },
            { key: "VOUCHER", name: "凭证与研发循环", health_score: 80, issue_count: 0, table_count: 2 },
          ],
        },
      },
    });
    ipoWorkpaperHubApi.listFindings.mockResolvedValue({
      data: {
        data: {
          items: [
            {
              id: 11,
              finding_no: "ICF-261230-001",
              anomaly_type: "MARGIN_PEER_DEVIATION",
              title: "毛利率异常偏离同类均值",
              project_id: 3,
              status: "OPEN",
            },
          ],
        },
      },
    });
  });

  it("renders cycle health cards and findings ledger", async () => {
    const { container } = render(<IpoWorkpaperHub />);
    expect(await screen.findByText("发行人 IPO 合规总控台")).toBeInTheDocument();
    expect(screen.getByText("收入循环")).toBeInTheDocument();
    expect(screen.getByText("成本循环")).toBeInTheDocument();
    expect(screen.getByText("总红灯数")).toBeInTheDocument();
    expect(screen.getByText("3 步外挂接入引导")).toBeInTheDocument();
    expect(screen.getByText("ICF-261230-001")).toBeInTheDocument();
    expect(
      screen.getByRole("button", {
        name: /一键生成并下载 IPO 四大循环迎检底稿包/,
      })
    ).toBeInTheDocument();
    // 5 张 KPI 卡桌面端一行：lg:grid-cols-5
    const kpiGrid = container.querySelector(".lg\\:grid-cols-5");
    expect(kpiGrid).toBeTruthy();
  });

  it("exports zip on click", async () => {
    const user = userEvent.setup();
    ipoWorkpaperHubApi.exportPackage.mockResolvedValue({
      data: new Blob(["PK"], { type: "application/zip" }),
      headers: { "content-disposition": 'filename="ipo_pack.zip"' },
    });
    const createObjectURL = vi.fn(() => "blob:mock");
    const revokeObjectURL = vi.fn();
    vi.stubGlobal("URL", { createObjectURL, revokeObjectURL });

    render(<IpoWorkpaperHub />);
    await screen.findByText("发行人 IPO 合规总控台");
    await user.click(
      screen.getByRole("button", {
        name: /一键生成并下载 IPO 四大循环迎检底稿包/,
      })
    );
    await waitFor(() => {
      expect(ipoWorkpaperHubApi.exportPackage).toHaveBeenCalled();
    });
  });
});
