import { describe, expect, it, vi, beforeEach } from "vitest";
import { render, screen, waitFor } from "@testing-library/react";
import VoucherEvidencePage from "./index";
import { voucherEvidenceApi } from "../../services/api/voucherEvidence";

vi.mock("../../services/api/voucherEvidence", () => ({
  voucherEvidenceApi: {
    getDashboard: vi.fn(),
    listMatches: vi.fn(),
    listEvidences: vi.fn(),
    reconcile: vi.fn(),
    extract: vi.fn(),
    importJson: vi.fn(),
    importCsv: vi.fn(),
    exportRedFlags: vi.fn(),
    linkEvidence: vi.fn(),
    resolve: vi.fn(),
  },
}));

describe("VoucherEvidencePage", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    voucherEvidenceApi.getDashboard.mockResolvedValue({
      data: {
        evidence_completeness_pct: 80,
        missing_evidence_count: 2,
        counterparty_mismatch_count: 1,
        amount_or_date_anomaly_count: 3,
      },
    });
    voucherEvidenceApi.listMatches.mockResolvedValue({
      data: {
        items: [
          {
            id: 1,
            match_no: "VEM260101001",
            voucher_no: "V001",
            voucher_type: "RECEIPT",
            primary_red_flag: "MISSING_EVIDENCE",
            status: "OPEN",
            voucher_amount: 1000,
            amount_variance: 0,
          },
        ],
      },
    });
    voucherEvidenceApi.listEvidences.mockResolvedValue({
      data: {
        items: [
          {
            id: 9,
            evidence_no: "VEE260101001",
            evidence_type: "BANK_RECEIPT",
            external_ref_no: "BR001",
            amount: 1000,
            evidence_date: "2026-01-01",
            source_system: "IMPORT",
          },
        ],
      },
    });
  });

  it("renders KPI and red-flag list", async () => {
    render(<VoucherEvidencePage />);
    await waitFor(() => {
      expect(screen.getByText("凭证外部证据勾稽")).toBeTruthy();
    });
    expect(screen.getByText("80%")).toBeTruthy();
    expect(screen.getAllByText("无证入账").length).toBeGreaterThan(0);
    await waitFor(() => {
      expect(screen.getByText("VEM260101001")).toBeTruthy();
    });
  });
});
