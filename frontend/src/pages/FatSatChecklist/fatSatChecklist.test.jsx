import { describe, expect, it, vi, beforeEach } from "vitest";
import { render, screen, fireEvent, waitFor } from "@testing-library/react";
import FatSatChecklist from "./index";
import { fatSatChecklistApi } from "../../services/api/fatSatChecklist";
import { usePermission } from "../../hooks/usePermission";

vi.mock("../../services/api/fatSatChecklist", () => ({
  fatSatChecklistApi: {
    listGroups: vi.fn(),
    listTemplates: vi.fn(),
    listRuns: vi.fn(),
    listDefects: vi.fn(),
    createTemplate: vi.fn(),
    createRun: vi.fn(),
    getRun: vi.fn(),
    updateResult: vi.fn(),
    closeDefect: vi.fn(),
    signInternal: vi.fn(),
    signCustomer: vi.fn(),
  },
}));

vi.mock("../../hooks/usePermission", () => ({
  usePermission: vi.fn(),
}));

vi.mock("../../components/layout", () => ({
  PageHeader: ({ title }) => <h1>{title}</h1>,
}));

describe("FAT/SAT 调试点检中心", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    usePermission.mockReturnValue({
      hasPermission: () => true,
      isLoading: false,
    });
    fatSatChecklistApi.listGroups.mockResolvedValue({
      data: {
        data: [{ code: "SAFETY_INTERLOCK", name: "安全互锁" }],
      },
    });
    fatSatChecklistApi.listTemplates.mockResolvedValue({
      data: {
        data: {
          items: [
            {
              id: 1,
              template_code: "FAT-ICT",
              template_name: "ICT 出厂模板",
              checklist_type: "FAT",
              equipment_type: "ICT",
              is_active: true,
            },
          ],
        },
      },
    });
    fatSatChecklistApi.listRuns.mockResolvedValue({
      data: { data: { items: [] } },
    });
    fatSatChecklistApi.listDefects.mockResolvedValue({
      data: { data: { items: [] } },
    });
  });

  it("无权限时不请求数据", () => {
    usePermission.mockReturnValue({
      hasPermission: () => false,
      isLoading: false,
    });
    render(<FatSatChecklist />);
    expect(screen.getByText(/无 FAT\/SAT 点检查看权限/)).toBeInTheDocument();
    expect(fatSatChecklistApi.listTemplates).not.toHaveBeenCalled();
  });

  it("渲染工作台并展示模板列表", async () => {
    render(<FatSatChecklist />);
    expect(await screen.findByText("FAT/SAT 调试点检中心")).toBeInTheDocument();
    expect(await screen.findByText("FAT-ICT")).toBeInTheDocument();
    expect(screen.getByText("ICT 出厂模板")).toBeInTheDocument();
  });

  it("可切换到缺陷队列标签", async () => {
    fatSatChecklistApi.listDefects.mockResolvedValue({
      data: {
        data: {
          items: [
            {
              id: 9,
              defect_no: "FSD-001",
              title: "急停互锁 不通过",
              is_blocker: true,
              status: "OPEN",
            },
          ],
        },
      },
    });
    render(<FatSatChecklist />);
    await screen.findByText("FAT/SAT 调试点检中心");
    fireEvent.click(screen.getByRole("button", { name: "缺陷队列" }));
    expect(await screen.findByText("FSD-001")).toBeInTheDocument();
    expect(screen.getByText("急停互锁 不通过")).toBeInTheDocument();
  });

  it("创建模板会调用管理接口", async () => {
    fatSatChecklistApi.createTemplate.mockResolvedValue({
      data: { data: { id: 2 } },
    });
    render(<FatSatChecklist />);
    await screen.findByText("FAT/SAT 调试点检中心");

    fireEvent.change(screen.getByPlaceholderText("模板编码"), {
      target: { value: "FAT-NEW" },
    });
    fireEvent.change(screen.getByPlaceholderText("模板名称"), {
      target: { value: "新模板" },
    });
    fireEvent.change(screen.getByPlaceholderText("设备类型"), {
      target: { value: "FCT" },
    });
    fireEvent.change(screen.getByPlaceholderText("首项编码"), {
      target: { value: "SAFE-01" },
    });
    fireEvent.change(screen.getByPlaceholderText("首项名称"), {
      target: { value: "急停" },
    });
    fireEvent.click(screen.getByRole("button", { name: "创建模板并加入首项" }));

    await waitFor(() => {
      expect(fatSatChecklistApi.createTemplate).toHaveBeenCalled();
    });
    const payload = fatSatChecklistApi.createTemplate.mock.calls[0][0];
    expect(payload.template_code).toBe("FAT-NEW");
    expect(payload.items[0].is_blocker).toBe(true);
  });
});
