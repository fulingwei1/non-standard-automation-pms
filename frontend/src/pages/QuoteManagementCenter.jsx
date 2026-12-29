import { useEffect, useMemo, useState } from "react";
import { useLocation, useNavigate } from "react-router-dom";
import { PageHeader } from "../components/layout";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "../components/ui/tabs";
import QuoteManagement from "./QuoteManagement";
import SalesTemplateCenter from "./SalesTemplateCenter";
import { MarginAnalysis } from "../components/quote";

const TAB_QUOTES = "quotes";
const TAB_MARGIN = "margin";
const TAB_TEMPLATES = "templates";

function getTabFromPath(pathname) {
  if (pathname.includes("/templates")) {
    return TAB_TEMPLATES;
  }
  if (pathname.includes("/margin")) {
    return TAB_MARGIN;
  }
  return TAB_QUOTES;
}

function getTabPath(pathname, tab) {
  const isSales = pathname.startsWith("/sales/");
  if (tab === TAB_MARGIN) {
    return isSales ? "/sales/quotes/margin" : "/cost-quotes/margin";
  }
  if (tab === TAB_TEMPLATES) {
    return isSales ? "/sales/templates" : "/cost-quotes/templates";
  }
  return isSales ? "/sales/quotes" : "/cost-quotes/quotes";
}

export default function QuoteManagementCenter() {
  const location = useLocation();
  const navigate = useNavigate();
  const [activeTab, setActiveTab] = useState(getTabFromPath(location.pathname));

  useEffect(() => {
    setActiveTab(getTabFromPath(location.pathname));
  }, [location.pathname]);

  const tabs = useMemo(
    () => [
      { value: TAB_QUOTES, label: "报价管理", path: getTabPath(location.pathname, TAB_QUOTES) },
      { value: TAB_MARGIN, label: "毛利分析", path: getTabPath(location.pathname, TAB_MARGIN) },
      { value: TAB_TEMPLATES, label: "报价模板", path: getTabPath(location.pathname, TAB_TEMPLATES) }
    ],
    [location.pathname]
  );

  const handleTabChange = (value) => {
    const target = (tabs || []).find((tab) => tab.value === value);
    if (target) {
      navigate(target.path);
      setActiveTab(value);
    }
  };

  return (
    <div className="space-y-6">
      <PageHeader
        title="报价管理"
        description="统一管理报价与报价模板"
      />

      <Tabs value={activeTab} onValueChange={handleTabChange}>
        <TabsList className="grid w-full grid-cols-3">
          {(tabs || []).map((tab) => (
            <TabsTrigger key={tab.value} value={tab.value}>
              {tab.label}
            </TabsTrigger>
          ))}
        </TabsList>

        <TabsContent value={TAB_QUOTES} className="space-y-6">
          <QuoteManagement embedded />
        </TabsContent>

        <TabsContent value={TAB_MARGIN} className="space-y-6">
          <MarginAnalysis />
        </TabsContent>

        <TabsContent value={TAB_TEMPLATES} className="space-y-6">
          <SalesTemplateCenter embedded />
        </TabsContent>
      </Tabs>
    </div>
  );
}
