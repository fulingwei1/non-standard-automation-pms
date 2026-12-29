import { describe, expect, it } from "vitest";
import { filterNavItemsByRole, getNavGroupsForRole } from "../sidebarUtils";

describe("sidebarUtils workbench isolation", () => {
  it("hides workbench entries the user cannot access", () => {
    const groups = [
      {
        label: "概览",
        items: [
          {
            name: "项目经理工作台",
            path: "/workbench/pm",
            workbenchKey: "pm",
            hideWhenDenied: true,
          },
          {
            name: "研发工程师工作台",
            path: "/workbench/engineer",
            workbenchKey: "engineer",
            hideWhenDenied: true,
          },
          {
            name: "老板/PMO异常总览",
            path: "/workbench/executive",
            workbenchKey: "executive",
            hideWhenDenied: true,
          },
          { name: "通知中心", path: "/notifications" },
        ],
      },
    ];

    const filtered = filterNavItemsByRole(groups, "pm", false, {
      user: { role: "pm", roles: ["pm"] },
      permissions: [],
    });

    const paths = filtered[0].items.map((i) => i.path);
    expect(paths).toContain("/workbench/pm");
    expect(paths).toContain("/notifications");
    expect(paths).not.toContain("/workbench/engineer");
    expect(paths).not.toContain("/workbench/executive");
  });

  it("keeps all workbenches for superuser", () => {
    const groups = getNavGroupsForRole("admin", true);
    const overview = groups.find((g) => g.label === "概览");
    const paths = (overview?.items || []).map((i) => i.path);
    expect(paths).toEqual(
      expect.arrayContaining([
        "/workbench/pm",
        "/workbench/engineer",
        "/workbench/executive",
      ]),
    );
  });

  it("uses dedicated nav for procurement role", () => {
    const groups = getNavGroupsForRole("procurement", false);
    expect(groups[0].label).toBe("采购工作台");
    expect(groups[0].items.some((i) => i.path === "/workstation/procurement")).toBe(
      true,
    );
  });
});
