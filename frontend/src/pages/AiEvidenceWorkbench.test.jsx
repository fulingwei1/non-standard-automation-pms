import { describe, expect, it, vi, beforeEach } from "vitest";
import { render, screen, waitFor, fireEvent } from "@testing-library/react";
import AiEvidenceWorkbench from "./AiEvidenceWorkbench";
import { aiEvidenceApi } from "../services/api/aiEvidence";

vi.mock("../services/api/aiEvidence", () => ({
  aiEvidenceApi: {
    getDashboard: vi.fn(),
    listDocuments: vi.fn(),
    getDocument: vi.fn(),
    upload: vi.fn(),
    uploadBatch: vi.fn(),
    reviewFields: vi.fn(),
    reExtract: vi.fn(),
    confirmLink: vi.fn(),
    unlink: vi.fn(),
  },
}));

describe("AiEvidenceWorkbench", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    // 模拟 Axios + ResponseModel 信封：response.data.data / response.formatted
    const dashboardPayload = {
      total_documents: 3,
      auto_linked_count: 1,
      pending_review_count: 2,
      conflict_count: 1,
    };
    const listPayload = {
      items: [
        {
          id: 11,
          original_filename: "contract.pdf",
          doc_type: "CONTRACT",
          status: "PENDING_REVIEW",
          doc_no: "HT001",
          has_conflict: true,
          confidence: 0.82,
        },
      ],
    };
    const detailPayload = {
      id: 11,
      original_filename: "contract.pdf",
      doc_type: "CONTRACT",
      status: "PENDING_REVIEW",
      doc_no: "HT001",
      counterparty_name: "华东智造",
      amount: "1000.00",
      doc_date: "2026-03-01",
      has_seal_or_signature: "YES",
      confidence: 0.82,
      extractor_provider: "rule_fallback",
      has_conflict: true,
      conflicts: [
        {
          code: "AMOUNT_MISMATCH",
          severity: "CRITICAL",
          message: "金额差异超阈值",
        },
      ],
      candidates: [
        {
          target_type: "PROJECT",
          target_id: 5,
          target_ref: "PJ001",
          match_score: 0.85,
          match_reasons: ["counterparty_name", "amount"],
          link_status: "AUTO_MATCHED",
          project_id: 5,
        },
      ],
      links: [],
    };
    aiEvidenceApi.getDashboard.mockResolvedValue({
      data: { success: true, code: 200, data: dashboardPayload },
      formatted: dashboardPayload,
    });
    aiEvidenceApi.listDocuments.mockResolvedValue({
      data: { success: true, code: 200, data: listPayload },
      formatted: listPayload,
    });
    aiEvidenceApi.getDocument.mockResolvedValue({
      data: { success: true, code: 200, data: detailPayload },
      formatted: detailPayload,
    });
  });

  it("renders summary cards and document queue", async () => {
    render(<AiEvidenceWorkbench />);
    await waitFor(() => {
      expect(screen.getByText("已入库原件")).toBeInTheDocument();
    });
    expect(screen.getByText("3")).toBeInTheDocument();
    expect(screen.getByText("AI 文档识别及证据关联")).toBeInTheDocument();
    await waitFor(() => {
      expect(screen.getByText("contract.pdf")).toBeInTheDocument();
    });
  });

  it("loads detail and shows match candidate", async () => {
    render(<AiEvidenceWorkbench />);
    await waitFor(() => screen.getByText("contract.pdf"));
    fireEvent.click(screen.getByText("contract.pdf"));
    await waitFor(() => {
      expect(screen.getByText("一键挂接")).toBeInTheDocument();
    });
    expect(screen.getByText(/金额差异超阈值/)).toBeInTheDocument();
    expect(aiEvidenceApi.getDocument).toHaveBeenCalledWith(11);
  });
});
