import { beforeEach, describe, expect, it, vi } from "vitest";
import { render, screen, waitFor } from "@testing-library/react";
import ModuleConfiguratorPanel from "./ModuleConfiguratorPanel";

vi.mock("../../services/api", () => ({
  default: {
    get: vi.fn(),
    post: vi.fn(),
    delete: vi.fn(),
  },
}));

import api from "../../services/api";

describe("ModuleConfiguratorPanel", () => {
  beforeEach(() => {
    vi.resetAllMocks();
    api.get.mockImplementation((url) => {
      if (url.endsWith("/selections")) {
        return Promise.resolve({ data: { data: { items: [] } } });
      }
      if (url.endsWith("/summary")) {
        return Promise.resolve({
          data: {
            data: {
              reuse_rate_station: 0,
              reuse_rate_amount: 0,
              total_cost: 0,
              max_lead_days: 0,
              pending_quote_count: 0,
            },
          },
        });
      }
      return Promise.resolve({ data: { data: { items: [] } } });
    });
  });

  it("renders configurator heading", async () => {
    render(<ModuleConfiguratorPanel flowId={9} canEdit={false} />);
    expect(screen.getByText("标准模块配置器")).toBeInTheDocument();
    await waitFor(() => {
      expect(api.get).toHaveBeenCalledWith("/ai-modules/configurator/flows/9/selections");
    });
  });
});