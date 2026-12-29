/**
 * AiSidebarPanel - AI智能定价 + 相似项目对标校准侧边栏
 */
import { useState } from "react";
import { Sparkles, ChevronRight, GitCompare } from "lucide-react";
import { Button } from "../../components/ui/button";
import { cn } from "../../lib/utils";
import IntelligentQuoteSidebar from "../../components/quote/IntelligentQuoteSidebar";
import QuoteCalibrationPanel from "../../components/quote/QuoteCalibrationPanel";

export default function AiSidebarPanel({
  selectedOpportunity,
  currentPrice,
  currentCost,
  items = [],
  quoteId,
  onApplyPrice,
  onApplyCalibrationItems,
  onClose,
}) {
  const [panelTab, setPanelTab] = useState("pricing");

  return (
    <div className="fixed right-0 top-0 h-full w-80 bg-slate-950 border-l border-slate-800 overflow-y-auto p-4 pt-20">
      <div className="flex items-center justify-between mb-4">
        <h3 className="text-sm font-semibold text-white flex items-center gap-2">
          <Sparkles className="w-4 h-4 text-purple-400" />
          报价智能辅助
        </h3>
        <Button
          variant="ghost"
          size="sm"
          onClick={onClose}
          className="h-6 w-6 p-0"
        >
          <ChevronRight className="w-4 h-4" />
        </Button>
      </div>

      <div className="mb-4 flex gap-1 rounded-lg bg-slate-900 p-1">
        <button
          type="button"
          onClick={() => setPanelTab("pricing")}
          className={cn(
            "flex-1 rounded-md px-2 py-1.5 text-xs",
            panelTab === "pricing" ? "bg-slate-700 text-white" : "text-slate-400",
          )}
        >
          AI定价
        </button>
        <button
          type="button"
          onClick={() => setPanelTab("calibration")}
          className={cn(
            "flex flex-1 items-center justify-center gap-1 rounded-md px-2 py-1.5 text-xs",
            panelTab === "calibration" ? "bg-slate-700 text-white" : "text-slate-400",
          )}
        >
          <GitCompare className="h-3 w-3" />
          历史对标校准
        </button>
      </div>

      {panelTab === "pricing" ? (
        <IntelligentQuoteSidebar
          opportunity={selectedOpportunity}
          currentPrice={currentPrice}
          currentCost={currentCost}
          onApplyPrice={onApplyPrice}
        />
      ) : (
        <QuoteCalibrationPanel
          quoteId={quoteId}
          opportunity={selectedOpportunity}
          items={items}
          totalPrice={currentPrice}
          costTotal={currentCost}
          onApplyItems={onApplyCalibrationItems}
        />
      )}
    </div>
  );
}
