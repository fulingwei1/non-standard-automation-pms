import { describe, it, expect } from "vitest";
import {
  isMissingSignedEvidence,
  statusLabel,
} from "../mobileFieldAcceptanceHelpers";

describe("mobileFieldAcceptanceHelpers", () => {
  it("labels pending signed evidence", () => {
    expect(
      statusLabel({
        pending_signed_document: true,
        is_officially_completed: false,
        status: "COMPLETED",
      }),
    ).toBe("缺客户签署件");
  });

  it("detects missing FINAL signed evidence", () => {
    expect(
      isMissingSignedEvidence({
        acceptance_type: "FINAL",
        status: "COMPLETED",
        is_officially_completed: false,
      }),
    ).toBe(true);
    expect(
      isMissingSignedEvidence({
        acceptance_type: "FINAL",
        status: "COMPLETED",
        is_officially_completed: true,
      }),
    ).toBe(false);
  });
});
