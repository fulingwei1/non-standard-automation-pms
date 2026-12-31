/**
 * 防回归：feishu-table 不得以未分层 CSS 压过 Tailwind utilities
 * （否则 TableCell 的 text-red-* / text-right 会被默认色/左对齐吞掉）
 */
import { readFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import { describe, expect, it } from "vitest";
import { render } from "@testing-library/react";

import { cn } from "../../../lib/utils";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "../table";

const __dirname = dirname(fileURLToPath(import.meta.url));
const INDEX_CSS = join(__dirname, "../../../index.css");

function extractLayerBlock(css, layerName) {
  const marker = `@layer ${layerName}`;
  const start = css.indexOf(marker);
  if (start < 0) return "";
  const brace = css.indexOf("{", start);
  if (brace < 0) return "";
  let depth = 0;
  for (let i = brace; i < css.length; i += 1) {
    if (css[i] === "{") depth += 1;
    else if (css[i] === "}") {
      depth -= 1;
      if (depth === 0) return css.slice(start, i + 1);
    }
  }
  return "";
}

describe("feishu-table layer + utility override", () => {
  it("keeps .feishu-table / .feishu-tag rules inside @layer components", () => {
    const css = readFileSync(INDEX_CSS, "utf8");
    const componentsLayer = extractLayerBlock(css, "components");
    expect(componentsLayer).toContain(".feishu-table");
    expect(componentsLayer).toContain(".feishu-tag");
    expect(componentsLayer).toContain(":where(.feishu-table td)");
    expect(componentsLayer).toContain(":where(.feishu-table th)");

    // 去掉 @layer components 块后，顶层不应再残留 feishu-table/tag 选择器
    const withoutComponents = css.replace(componentsLayer, "");
    expect(withoutComponents).not.toMatch(/\.feishu-table\b/);
    expect(withoutComponents).not.toMatch(/\.feishu-tag\b/);
  });

  it("cn/twMerge lets caller text-red-600 text-right replace defaults", () => {
    const head = cn(
      "h-[38px] px-3 text-left align-middle text-xs font-medium text-muted-foreground",
      "text-right",
    );
    expect(head).toContain("text-right");
    expect(head).not.toContain("text-left");

    const cell = cn(
      "h-11 px-3 align-middle text-[13px] text-foreground",
      "text-red-600 text-right",
    );
    expect(cell).toContain("text-red-600");
    expect(cell).toContain("text-right");
    expect(cell).not.toContain("text-foreground");
  });

  it("TableHead / TableCell keep caller utility classes on the DOM node", () => {
    const { container } = render(
      <Table>
        <TableHeader>
          <TableRow>
            <TableHead className="text-right">金额</TableHead>
          </TableRow>
        </TableHeader>
        <TableBody>
          <TableRow>
            <TableCell className="text-red-600 text-right">-1,200.00</TableCell>
          </TableRow>
        </TableBody>
      </Table>,
    );

    const table = container.querySelector("table");
    expect(table?.className).toContain("feishu-table");

    const th = container.querySelector("th");
    expect(th?.className).toContain("text-right");
    expect(th?.className).not.toContain("text-left");

    const td = container.querySelector("td");
    expect(td?.className).toContain("text-red-600");
    expect(td?.className).toContain("text-right");
    expect(td?.className).not.toContain("text-foreground");
  });

  it("documents that production CSS uses :where() for override-friendly defaults", () => {
    const css = readFileSync(INDEX_CSS, "utf8");
    // 生产路径依赖 :where + @layer components；计算样式由 Playwright 真浏览器断言覆盖
    expect(css).toMatch(/:where\(\.feishu-table td\)\s*\{[^}]*color:\s*var\(--text-primary\)/s);
    expect(css).toMatch(/:where\(\.feishu-table th\)\s*\{[^}]*text-align:\s*left/s);
    expect(css).toMatch(/--table-header-height:\s*38px/);
    expect(css).toMatch(/--table-row-height:\s*44px/);
  });
});

