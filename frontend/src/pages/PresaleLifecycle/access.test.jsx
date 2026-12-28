import { it, expect, vi, describe } from "vitest";
import { render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import NavGroup from "../../components/layout/NavGroup";
import { defaultNavGroups } from "../../components/layout/sidebarConfig/default";
import { decisionText } from "./common";
vi.unmock("react-router-dom");
const nav = defaultNavGroups.find((g) => g.label === "售前技术");
const entries = {
  ...nav,
  items: nav.items.filter((item) =>
    ["/presales/lifecycle", "/presales/project-library"].includes(item.path),
  ),
};
describe("售前岗位菜单", () => {
  it.each([
    ["销售经理", ["quote:create", "opportunity:read"], true, false],
    ["技术评审", ["presale:manage"], true, false],
    [
      "审批岗",
      ["approval:read", "approval:approve", "contract:read"],
      true,
      false,
    ],
    ["项目管理", ["cost:read", "project:read"], true, true],
    ["历史项目读取", ["knowledge:read", "project:read"], true, true],
    ["缺少项目读取", ["knowledge:read"], true, false],
    ["仅有无关权限", ["department:read"], false, false],
  ])("%s", (_, permissions, flow, library) => {
    render(
      <MemoryRouter>
        <NavGroup
          group={entries}
          iconMap={{}}
          checkPermission={(code) => permissions.includes(code)}
        />
      </MemoryRouter>,
    );
    expect(Boolean(screen.queryByRole("link", { name: /售前到交付/ }))).toBe(
      flow,
    );
    expect(
      Boolean(screen.queryByRole("link", { name: /历史项目与核价/ })),
    ).toBe(library);
  });
  it("状态含等待、转交与未知状态时都展示中文", () => {
    expect(decisionText("waiting")).toContain("等待");
    expect(decisionText("TRANSFERRED")).toBe("已转审");
    expect(decisionText("CUSTOM_STATE")).toBe("状态待核对");
  });
});
