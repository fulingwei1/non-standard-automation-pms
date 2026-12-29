import { describe, expect, it } from "vitest";
import {
  toRfqCreateLines,
  rowMatchesAppliedRfq,
  isEditableMaterialRow,
} from "./rfqHelpers";

describe("toRfqCreateLines", () => {
  it("maps pending lines including price_status and drops unknown fields", () => {
    const payload = toRfqCreateLines([
      {
        line_index: 0,
        name: "传感器",
        unit: "件",
        quantity: "2",
        specification: "PNP",
        material_code: "SNS-1",
        station_group: "站A",
        estimated_amount: "0",
        cost_line_key: "CL-aaa",
        price_status: "待询价",
        extra_ui_only: true,
      },
    ]);
    expect(payload).toEqual([
      {
        line_index: 0,
        name: "传感器",
        unit: "件",
        quantity: "2",
        specification: "PNP",
        material_code: "SNS-1",
        station_group: "站A",
        estimated_amount: "0",
        cost_line_key: "CL-aaa",
        price_status: "待询价",
      },
    ]);
    expect(payload[0].extra_ui_only).toBeUndefined();
  });
});

describe("rowMatchesAppliedRfq", () => {
  const pending = [
    {
      cost_line_key: "CL-a",
      name: "同名传感器",
      specification: "PNP",
      station_group: "站A",
    },
    {
      cost_line_key: "CL-b",
      name: "同名传感器",
      specification: "PNP",
      station_group: "站B",
    },
  ];

  const rowA = {
    kind: "material",
    name: "同名传感器",
    specification: "PNP",
    station_group: "站A",
    cost_line_key: undefined,
  };
  const rowB = {
    kind: "material",
    name: "同名传感器",
    specification: "PNP",
    station_group: "站B",
  };

  it("does not cross-station overwrite same-named materials", () => {
    const rfqA = { cost_line_key: "CL-a" };
    expect(rowMatchesAppliedRfq(rowA, rfqA, pending)).toBe(true);
    expect(rowMatchesAppliedRfq(rowB, rfqA, pending)).toBe(false);
  });

  it("matches by exact cost_line_key on the editable row", () => {
    const row = { ...rowB, cost_line_key: "CL-b" };
    expect(rowMatchesAppliedRfq(row, { cost_line_key: "CL-b" }, [])).toBe(true);
    expect(rowMatchesAppliedRfq(row, { cost_line_key: "CL-a" }, [])).toBe(false);
  });

  it("never falls back to name-only matching", () => {
    expect(
      rowMatchesAppliedRfq(rowA, { cost_line_key: "CL-missing" }, pending),
    ).toBe(false);
    expect(rowMatchesAppliedRfq(rowA, { cost_line_key: "" }, pending)).toBe(
      false,
    );
  });

  it("treats PURCHASE kind rows as editable materials", () => {
    expect(isEditableMaterialRow({ kind: "PURCHASE", name: "阀" })).toBe(true);
    expect(isEditableMaterialRow({ kind: "labor", name: "装配" })).toBe(false);
  });
});
