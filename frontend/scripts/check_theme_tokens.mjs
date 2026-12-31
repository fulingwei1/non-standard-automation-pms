#!/usr/bin/env node
/**
 * 主题 Token 防回归：扫描外框与 IPO 核心页面，禁止裸写不适配深浅模式的硬编码色。
 *
 * 用法：node frontend/scripts/check_theme_tokens.mjs
 * 退出码：0 通过；1 发现违规
 */

import { readFileSync, readdirSync, statSync } from "node:fs";
import { join, relative } from "node:path";
import { fileURLToPath } from "node:url";

const __dirname = fileURLToPath(new URL(".", import.meta.url));
const FRONTEND_ROOT = join(__dirname, "..");
const SRC = join(FRONTEND_ROOT, "src");

/** 必须扫描的外框 + IPO 核心路径（相对 frontend/src） */
const SCOPES = [
  "components/layout",
  "pages/Login.jsx",
  "pages/IpoWorkpaperHub",
  "pages/ErpConnectorWorkbench",
  "pages/RevenueCompliance",
  "pages/MarginWaterfall",
  "pages/IpoInventoryCompliance",
  "pages/TimesheetCostRdBridge",
  "pages/VoucherEvidence",
  "pages/AiEvidenceWorkbench.jsx",
  "pages/ExternalAuditAccessPage.jsx",
  "pages/ExternalAuditIssueDialog.jsx",
  "components/ui/tabs.jsx",
  "components/ui/badge.jsx",
  "components/ui/table.jsx",
  "components/ui/input.jsx",
  "components/ui/textarea.jsx",
  "components/ui/FormField.jsx",
  "components/ui/card.jsx",
  "components/ui/button.jsx",
  "lib/formControlTheme.js",
  "context/ThemeContext.jsx",
  "App.jsx",
];

/**
 * 裸浅色表面（无 dark: 配套时在深色模式下会刺眼白块）
 * 允许同行出现 dark: 则放行。
 */
const BARE_LIGHT_SURFACE =
  /\b(?:bg-white|bg-slate-50|bg-gray-50|bg-zinc-50|bg-neutral-50|bg-blue-50|bg-sky-50|bg-indigo-50|bg-amber-50|bg-yellow-50|bg-emerald-50|bg-green-50|bg-rose-50|bg-red-50|bg-orange-50|bg-violet-50|bg-purple-50)\b/;

/**
 * 仅暗色写死的背景（无 dark: 前缀）——浅色模式下会在白卡片里出现纯黑控件/区块。
 * `dark:bg-slate-900` 放行；裸 `bg-slate-900` / `bg-zinc-900` / `bg-slate-800` 拦截。
 */
const BARE_DARK_SURFACE =
  /(?<![\w-])(?<!dark:)bg-(?:slate|zinc|neutral|gray)-(?:800|900)(?:\/[\d.]+)?\b/;

const ALLOW_IF_DARK_NEARBY = /dark:/;

const EXT_OK = /\.(jsx?|tsx?|css)$/;

function walk(absPath, out = []) {
  const st = statSync(absPath);
  if (st.isFile()) {
    if (EXT_OK.test(absPath)) out.push(absPath);
    return out;
  }
  if (!st.isDirectory()) return out;
  for (const name of readdirSync(absPath)) {
    if (name === "__tests__" || name === "node_modules") continue;
    walk(join(absPath, name), out);
  }
  return out;
}

function collectFiles() {
  const files = [];
  for (const scope of SCOPES) {
    const abs = join(SRC, scope);
    try {
      walk(abs, files);
    } catch {
      console.warn(`[theme-tokens] skip missing scope: ${scope}`);
    }
  }
  return [...new Set(files)];
}

function scanLine(line, filePath) {
  const trimmed = line.trim();
  if (trimmed.startsWith("//") || trimmed.startsWith("*")) return null;
  if (filePath.endsWith(".css") && line.includes("var(--")) return null;

  // 1) 裸浅色表面且无 dark: 配套
  if (BARE_LIGHT_SURFACE.test(line) && !ALLOW_IF_DARK_NEARBY.test(line)) {
    return "bare-light-surface";
  }

  // 2) 裸暗色背景（非 dark:bg-*）
  if (BARE_DARK_SURFACE.test(line)) {
    return "bare-dark-surface";
  }

  return null;
}

function scanFile(filePath) {
  const rel = relative(FRONTEND_ROOT, filePath);
  const text = readFileSync(filePath, "utf8");
  const lines = text.split(/\r?\n/);
  const hits = [];

  lines.forEach((line, idx) => {
    const kind = scanLine(line, filePath);
    if (!kind) return;
    hits.push({
      line: idx + 1,
      kind,
      text: line.trim().slice(0, 160),
    });
  });

  return hits.length ? { rel, hits } : null;
}

/** feishu-table/tag 必须在 @layer components，禁止未分层规则压过 utilities */
function assertFeishuTableLayered() {
  const cssPath = join(SRC, "index.css");
  let css = "";
  try {
    css = readFileSync(cssPath, "utf8");
  } catch {
    console.error("[theme-tokens] FAIL — missing src/index.css");
    process.exit(1);
  }

  const marker = "@layer components";
  const start = css.indexOf(marker);
  if (start < 0) {
    console.error(
      "[theme-tokens] FAIL — src/index.css missing @layer components (required for .feishu-table)",
    );
    process.exit(1);
  }
  const brace = css.indexOf("{", start);
  let depth = 0;
  let end = -1;
  for (let i = brace; i < css.length; i += 1) {
    if (css[i] === "{") depth += 1;
    else if (css[i] === "}") {
      depth -= 1;
      if (depth === 0) {
        end = i;
        break;
      }
    }
  }
  const layerBlock = end > 0 ? css.slice(start, end + 1) : "";
  if (!layerBlock.includes(".feishu-table") || !layerBlock.includes(".feishu-tag")) {
    console.error(
      "[theme-tokens] FAIL — .feishu-table / .feishu-tag must live inside @layer components",
    );
    process.exit(1);
  }
  const outside = `${css.slice(0, start)}${css.slice(end + 1)}`;
  if (/\.feishu-table\b/.test(outside) || /\.feishu-tag\b/.test(outside)) {
    console.error(
      "[theme-tokens] FAIL — unlayered .feishu-table/.feishu-tag found (would override Tailwind utilities in v4)",
    );
    process.exit(1);
  }
}

function main() {
  assertFeishuTableLayered();

  const files = collectFiles();
  const violations = files.map(scanFile).filter(Boolean);

  if (violations.length === 0) {
    console.log(
      `[theme-tokens] OK — scanned ${files.length} files under IPO/layout scopes`,
    );
    process.exit(0);
  }

  console.error(
    `[theme-tokens] FAIL — ${violations.length} file(s) with bare light/dark surfaces (add dark: pair or use semantic tokens):\n`,
  );
  for (const v of violations) {
    console.error(`  ${v.rel}`);
    for (const h of v.hits.slice(0, 12)) {
      console.error(`    L${h.line} [${h.kind}]: ${h.text}`);
    }
    if (v.hits.length > 12) {
      console.error(`    … +${v.hits.length - 12} more`);
    }
  }
  process.exit(1);
}

main();
