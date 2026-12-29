import { describe, expect, it } from "vitest";
import { nextStage, STAGE_ORDER, unwrapList } from "../helpers";

describe("OutsourcingIqcWorkbench helpers", () => {
  it("advances stages in order", () => {
    expect(nextStage("MATERIAL_PREP")).toBe("ROUGH_MACHINING");
    expect(nextStage("FINISH_MACHINING")).toBe("SURFACE_TREATMENT");
    expect(nextStage("RECEIVED")).toBeNull();
    expect(STAGE_ORDER).toHaveLength(7);
  });

  it("unwraps list payloads", () => {
    expect(unwrapList({ items: [1] })).toEqual([1]);
    expect(unwrapList({ data: { items: [2] } })).toEqual([2]);
    expect(unwrapList([3])).toEqual([3]);
    expect(unwrapList({})).toEqual([]);
  });
});
