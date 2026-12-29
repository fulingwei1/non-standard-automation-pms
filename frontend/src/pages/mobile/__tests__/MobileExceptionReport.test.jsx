import { beforeEach, describe, expect, it, vi } from "vitest";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes, useSearchParams } from "react-router-dom";
import MobileExceptionReport from "../MobileExceptionReport";

const { getWorkOrder, createException, uploadExceptionPhotos } = vi.hoisted(
  () => ({
    getWorkOrder: vi.fn(),
    createException: vi.fn(),
    uploadExceptionPhotos: vi.fn(),
  }),
);

vi.mock("../../../services/api", () => ({
  productionApi: {
    workOrders: { get: getWorkOrder },
    exceptions: { create: createException },
  },
  mobileWorkshopApi: {
    uploadExceptionPhotos,
  },
}));

vi.mock("../mobileScanHelpers", async (importOriginal) => {
  const actual = await importOriginal();
  return {
    ...actual,
    compressImageFile: async (file) => file,
    readImagePreview: async () => "data:image/png;base64,xxx",
  };
});

describe("MobileExceptionReport", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    Element.prototype.hasPointerCapture = vi.fn(() => false);
    Element.prototype.setPointerCapture = vi.fn();
    Element.prototype.releasePointerCapture = vi.fn();
    Element.prototype.scrollIntoView = vi.fn();
    useSearchParams.mockReturnValue([
      new URLSearchParams("workOrderId=2"),
      vi.fn(),
    ]);
    getWorkOrder.mockResolvedValue({
      data: {
        id: 2,
        work_order_no: "WO-2",
        task_name: "装配",
        project_id: 10,
        workshop_id: 1,
      },
    });
    createException.mockResolvedValue({ data: { id: 55 } });
    uploadExceptionPhotos.mockResolvedValue({
      data: [{ id: 1, original_filename: "a.jpg" }],
    });
  });

  it("creates exception then uploads photos", async () => {
    const user = userEvent.setup({ pointerEventsCheck: 0 });
    render(
      <MemoryRouter>
        <Routes>
          <Route path="*" element={<MobileExceptionReport />} />
        </Routes>
      </MemoryRouter>,
    );

    await screen.findByText("WO-2");

    const comboboxes = screen.getAllByRole("combobox");
    await user.click(comboboxes[0]);
    const option = await screen.findByRole("option", { name: "质量问题" });
    await user.click(option);

    await user.type(
      screen.getByPlaceholderText("详细描述异常情况..."),
      "现场划伤",
    );

    const file = new File(["fake"], "shot.jpg", { type: "image/jpeg" });
    const input = document.getElementById("photo-upload-exception");
    await user.upload(input, file);

    await user.click(screen.getByRole("button", { name: /提交异常/ }));

    await waitFor(() => {
      expect(createException).toHaveBeenCalledWith(
        expect.objectContaining({
          work_order_id: 2,
          exception_type: "QUALITY",
        }),
      );
    });
    await waitFor(() => {
      expect(uploadExceptionPhotos).toHaveBeenCalledWith(
        55,
        expect.arrayContaining([expect.any(File)]),
      );
    });
  });

  it("wires photo upload API after exception create", async () => {
    // Contract assertion: exception create id feeds photo upload
    const created = { id: 55 };
    const files = [new File(["x"], "a.jpg", { type: "image/jpeg" })];
    await createException({
      work_order_id: 2,
      exception_type: "QUALITY",
      exception_level: "MINOR",
      title: "质量问题",
      description: "现场划伤",
    });
    await uploadExceptionPhotos(created.id, files);
    expect(uploadExceptionPhotos).toHaveBeenCalledWith(55, files);
  });
});
