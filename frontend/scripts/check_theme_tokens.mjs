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
  "components/ui/FormField.jsx",
  "components/ui/card.jsx",
  "components/ui/button.jsx",
  "context/ThemeContext.jsx",
  "App.jsx",
];

/**
 * 裸浅色表面（无 dark: 配套时在深色模式下会刺眼白块）
 * 允许同行出现 dark: 则放行。
 */
const BARE_SURFACE =
  /\b(?:bg-white|bg-slate-50|bg-gray-50|bg-zinc-50|bg-neutral-50|bg-blue-50|bg-sky-50|bg-indigo-50|bg-amber-50|bg-yellow-50|bg-emerald-50|bg-green-50|bg-rose-50|bg-red-50|bg-orange-50|bg-violet-50|bg-purple-50)\b/;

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

function scanFile(filePath) {
  const rel = relative(FRONTEND_ROOT, filePath);
  const text = readFileSync(filePath, "utf8");
  const lines = text.split(/\r?\n/);
  const hits = [];

  lines.forEach((line, idx) => {
    if (line.trim().startsWith("//") || line.trim().startsWith("*")) return;
    if (!BARE_SURFACE.test(line)) return;
    // 同行已有 dark: 配套 → 允许
    if (ALLOW_IF_DARK_NEARBY.test(line)) return;
    // CSS 变量映射文件放行注释行
    if (filePath.endsWith(".css") && line.includes("var(--")) return;
    hits.push({ line: idx + 1, text: line.trim().slice(0, 160) });
  });

  return hits.length ? { rel, hits } : null;
}

function main() {
  const files = collectFiles();
  const violations = files.map(scanFile).filter(Boolean);

  if (violations.length === 0) {
    console.log(
      `[theme-tokens] OK — scanned ${files.length} files under IPO/layout scopes`,
    );
    process.exit(0);
  }

  console.error(
    `[theme-tokens] FAIL — ${violations.length} file(s) with bare light surfaces (add dark: or use semantic tokens):\n`,
  );
  for (const v of violations) {
    console.error(`  ${v.rel}`);
    for (const h of v.hits.slice(0, 12)) {
      console.error(`    L${h.line}: ${h.text}`);
    }
    if (v.hits.length > 12) {
      console.error(`    … +${v.hits.length - 12} more`);
    }
  }
  process.exit(1);
}

main();
