import { describe, expect, it, vi, beforeEach } from "vitest";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import PresaleDocumentSuitePage from "../index";

const suiteApi = vi.hoisted(() => ({
  suite: vi.fn(),
  detectDrift: vi.fn(),
  regenerate: vi.fn(),
  generateAgreement: vi.fn(),
  updateAgreementContent: vi.fn(),
  submitAgreementReview: vi.fn(),
  finalizeAgreement: vi.fn(),
  syncAcceptance: vi.fn(),
  exportAgreement: vi.fn(),
  generateContractDraft: vi.fn(),
  convertContractDraft: vi.fn(),
  exportContractDraft: vi.fn(),
}));

vi.mock("../../../services/presaleDocumentSuite", () => ({
  documentSuite: suiteApi,
}));

vi.mock("../../../components/layout", () => ({
  PageHeader: ({ title }) => <h1>{title}</h1>,
}));

describe("PresaleDocumentSuitePage", () => {
  beforeEach(() => {
    Object.values(suiteApi).forEach((fn) => fn.mockReset());
    suiteApi.suite.mockResolvedValue({
      opportunity_id: 7,
      opportunity_name: "测试商机",
      chain: [
        { key: "requirement", title: "需求拆解/冻结", state: "OK", label: "正常", status: "FROZEN" },
        { key: "proposal", title: "技术方案", state: "OK", label: "正常", status: "ENGINEERED" },
        { key: "quote", title: "报价方案", state: "OK", label: "正常", status: "APPROVED" },
        {
          key: "technical_agreement",
          title: "技术协议",
          state: "MISSING",
          label: "未生成",
        },
        {
          key: "commercial_contract",
          title: "商务合同",
          state: "MISSING",
          label: "未生成",
        },
      ],
      quote: { id: 11, quote_code: "Q-1", status: "APPROVED" },
      technical_agreement: null,
      contract_draft: null,
    });
  });

  it("loads suite by opportunity id and shows five-step chain", async () => {
    const user = userEvent.setup();
    render(
      <MemoryRouter initialEntries={["/presales/document-suite"]}>
        <PresaleDocumentSuitePage />
      </MemoryRouter>,
    );

    expect(screen.getByText("售前五件套")).toBeInTheDocument();
    const input = screen.getByDisplayValue("");
    await user.clear(input);
    await user.type(input, "7");
    await user.click(screen.getByText("加载五件套"));

    await waitFor(() => {
      expect(suiteApi.suite).toHaveBeenCalledWith(7);
    });
    expect(await screen.findByText("测试商机")).toBeInTheDocument();
    expect(screen.getByText("需求拆解/冻结")).toBeInTheDocument();
    expect(screen.getAllByText("技术协议").length).toBeGreaterThanOrEqual(1);
    expect(screen.getAllByText(/商务合同/).length).toBeGreaterThanOrEqual(1);
  });
});
