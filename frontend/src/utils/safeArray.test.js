import { describe, expect, it } from "vitest";
import { asArray } from "./safeArray";

describe("asArray", () => {
  it("returns the same array when given an array", () => {
    const items = [{ id: 1 }];
    expect(asArray(items)).toBe(items);
  });

  it("returns an empty array for nullish and non-array values", () => {
    expect(asArray(null)).toEqual([]);
    expect(asArray(undefined)).toEqual([]);
    expect(asArray({ items: [1] })).toEqual([]);
    expect(asArray("abc")).toEqual([]);
    expect(asArray(0)).toEqual([]);
  });
});
