import { afterEach, describe, expect, it, vi } from "vitest";
import { parseStoredUser } from "./parseStoredUser";

describe("parseStoredUser", () => {
  afterEach(() => {
    localStorage.clear();
    vi.restoreAllMocks();
  });

  it("returns parsed user object", () => {
    localStorage.setItem("user", JSON.stringify({ id: 7, name: "Ada" }));
    expect(parseStoredUser()).toEqual({ id: 7, name: "Ada" });
  });

  it("returns fallback when storage is empty", () => {
    expect(parseStoredUser({ name: "用户" })).toEqual({ name: "用户" });
  });

  it("returns fallback when JSON is invalid", () => {
    const warn = vi.spyOn(console, "warn").mockImplementation(() => {});
    localStorage.setItem("user", "{not-json");
    expect(parseStoredUser({ name: "用户" })).toEqual({ name: "用户" });
    expect(warn).toHaveBeenCalled();
  });

  it("returns fallback when parsed value is not an object", () => {
    localStorage.setItem("user", JSON.stringify(["x"]));
    expect(parseStoredUser({ role: "admin" })).toEqual({ role: "admin" });
  });
});
