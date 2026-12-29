import { describe, expect, it, vi } from "vitest";
import {
  extractErrorMessage,
  handleScannerKeyDown,
  navigateFromScanResult,
  unwrapApiData,
} from "../mobileScanHelpers";

describe("mobileScanHelpers", () => {
  it("unwraps nested api payloads", () => {
    expect(unwrapApiData({ data: { data: { id: 1 } } })).toEqual({ id: 1 });
    expect(unwrapApiData({ data: { id: 2 } })).toEqual({ id: 2 });
  });

  it("extracts fastapi detail errors", () => {
    expect(
      extractErrorMessage({ response: { data: { detail: "boom" } } }),
    ).toBe("boom");
    expect(
      extractErrorMessage({
        response: { data: { detail: [{ msg: "a" }, { msg: "b" }] } },
      }),
    ).toBe("a; b");
  });

  it("handles PDA enter key submit", () => {
    const onSubmit = vi.fn();
    const prevented = handleScannerKeyDown(
      { key: "Enter", preventDefault: vi.fn(), target: { value: "WO:1" } },
      onSubmit,
    );
    expect(prevented).toBe(true);
    expect(onSubmit).toHaveBeenCalledWith("WO:1");
  });

  it("navigates from scan resolve result", () => {
    const navigate = vi.fn();
    navigateFromScanResult(navigate, {
      scan_type: "WS",
      entity_id: 9,
      code: "ST-1",
    });
    expect(navigate).toHaveBeenCalledWith(
      expect.stringContaining("/mobile/exception-report?workstationId=9"),
    );
  });
});
