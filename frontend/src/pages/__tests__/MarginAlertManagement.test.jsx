import { beforeEach, describe, expect, it, vi } from "vitest";
import { render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import MarginAlertManagement from "../MarginAlertManagement";

const marginAlertApiMock = vi.hoisted(() => ({
  listPending: vi.fn(),
  listRecords: vi.fn(),
  listConfigs: vi.fn(),
  approve: vi.fn(),
  reject: vi.fn(),
}));

vi.mock("../../services/api/marginAlert", () => ({
  marginAlertApi: marginAlertApiMock,
}));

describe("MarginAlertManagement", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    marginAlertApiMock.listPending.mockResolvedValue({ data: [] });
    marginAlertApiMock.listRecords.mockResolvedValue({ data: { items: [] } });
    marginAlertApiMock.listConfigs.mockResolvedValue({ formatted: [] });
  });

  it("renders page title after loading", async () => {
    render(
      <MemoryRouter>
        <MarginAlertManagement />
      </MemoryRouter>
    );

    await waitFor(() => {
      expect(marginAlertApiMock.listPending).toHaveBeenCalled();
    });

    expect(await screen.findByText("毛利率预警管理")).toBeInTheDocument();
  });
});