import { describe, expect, it, vi, beforeEach } from "vitest";
import { render, screen, fireEvent, waitFor } from "@testing-library/react";
import EquipmentCalibrationDepreciation from "./index";
import { equipmentCalibrationApi } from "../../services/api/equipmentCalibrationDepreciation";

vi.mock("../../services/api/equipmentCalibrationDepreciation", () => ({
  equipmentCalibrationApi: {
    listAssets: vi.fn(),
    createAsset: vi.fn(),
    preUseCheck: vi.fn(),
    uploadCertificate: vi.fn(),
    listMachineHours: vi.fn(),
    createMachineHour: vi.fn(),
    generateDepreciation: vi.fn(),
    listDepreciation: vi.fn(),
    exportDepreciationCsv: vi.fn(),
  },
}));

describe("EquipmentCalibrationDepreciation", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    equipmentCalibrationApi.listAssets.mockResolvedValue({
      data: {
        items: [
          {
            id: 1,
            asset_no: "EQ-001",
            name: "三坐标",
            ownership_type: "SHARED",
            calibration_valid_until: "2026-01-10",
            status: "WARNING",
            is_locked: false,
          },
          {
            id: 2,
            asset_no: "EQ-002",
            name: "万用表",
            ownership_type: "RD_ONLY",
            calibration_valid_until: "2025-01-01",
            status: "CALIBRATION_EXPIRED",
            is_locked: true,
          },
        ],
      },
    });
    equipmentCalibrationApi.listMachineHours.mockResolvedValue({
      data: { items: [] },
    });
    equipmentCalibrationApi.listDepreciation.mockResolvedValue({ data: [] });
  });

  it("renders asset board with calibration traffic lights", async () => {
    render(<EquipmentCalibrationDepreciation />);
    expect(await screen.findByText("设备校准与研发折旧分摊")).toBeInTheDocument();
    expect(await screen.findByText("EQ-001")).toBeInTheDocument();
    expect(screen.getByText(/黄灯·临期/)).toBeInTheDocument();
    expect(screen.getByText(/红灯·过期锁定/)).toBeInTheDocument();
  });

  it("calls pre-use check for an asset", async () => {
    equipmentCalibrationApi.preUseCheck.mockResolvedValue({
      data: { allowed: true, message: "校准有效，允许用于检验/调试" },
    });
    render(<EquipmentCalibrationDepreciation />);
    const buttons = await screen.findAllByText("使用前校验");
    fireEvent.click(buttons[0]);
    await waitFor(() => {
      expect(equipmentCalibrationApi.preUseCheck).toHaveBeenCalled();
    });
  });
});
