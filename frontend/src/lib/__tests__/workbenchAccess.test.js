import { describe, expect, it } from "vitest";
import {
  canAccessWorkbench,
  getPrimaryWorkbenchPath,
  getUserRoleCodes,
  isAdminUser,
  listAccessibleWorkbenches,
  WORKBENCH_PATHS,
} from "../workbenchAccess";

describe("workbenchAccess", () => {
  it("extracts role codes from multi-role user", () => {
    const user = {
      role: "pm",
      roles: [{ role_code: "pmc" }, { role_code: "ME" }],
    };
    const codes = getUserRoleCodes(user);
    expect(codes).toEqual(expect.arrayContaining(["pm", "pmc", "ME"]));
  });

  it("isolates workbenches by role (no cross-visibility)", () => {
    const pm = { role: "pm", roles: ["pm"] };
    const eng = { role: "me_engineer", roles: ["me_engineer"] };
    const boss = { role: "chairman", roles: ["chairman"] };

    expect(canAccessWorkbench(pm, [], "pm")).toBe(true);
    expect(canAccessWorkbench(pm, [], "engineer")).toBe(false);
    expect(canAccessWorkbench(pm, [], "executive")).toBe(false);

    expect(canAccessWorkbench(eng, [], "engineer")).toBe(true);
    expect(canAccessWorkbench(eng, [], "pm")).toBe(false);

    expect(canAccessWorkbench(boss, [], "executive")).toBe(true);
    expect(canAccessWorkbench(boss, [], "pm")).toBe(false);
  });

  it("unions workbenches when user has multiple roles", () => {
    const user = {
      roles: [{ role_code: "pm" }, { role_code: "me_engineer" }],
    };
    expect(listAccessibleWorkbenches(user, [])).toEqual(
      expect.arrayContaining(["pm", "engineer"]),
    );
    expect(listAccessibleWorkbenches(user, []).includes("executive")).toBe(false);
  });

  it("allows workbench via permission code without matching role", () => {
    const user = { role: "sales", roles: ["sales"] };
    expect(canAccessWorkbench(user, ["workbench:executive"], "executive")).toBe(true);
    expect(canAccessWorkbench(user, [], "executive")).toBe(false);
  });

  it("admin / superuser sees all three workbenches", () => {
    const admin = { role: "admin", roles: ["admin"], is_superuser: false };
    const superuser = { role: "pm", is_superuser: true };
    expect(listAccessibleWorkbenches(admin, [])).toEqual([
      "executive",
      "pm",
      "engineer",
    ]);
    expect(isAdminUser(superuser)).toBe(true);
    expect(canAccessWorkbench(superuser, [], "executive")).toBe(true);
  });

  it("picks primary home path by priority executive > pm > engineer", () => {
    expect(
      getPrimaryWorkbenchPath({ roles: ["pm", "me_engineer"] }, []),
    ).toBe(WORKBENCH_PATHS.pm);
    expect(
      getPrimaryWorkbenchPath({ roles: ["chairman", "pm"] }, []),
    ).toBe(WORKBENCH_PATHS.executive);
    expect(
      getPrimaryWorkbenchPath({ roles: ["rd_engineer"] }, []),
    ).toBe(WORKBENCH_PATHS.engineer);
    expect(
      getPrimaryWorkbenchPath({ roles: ["admin"] }, [], "/workstation/management"),
    ).toBe("/workstation/management");
  });
});
