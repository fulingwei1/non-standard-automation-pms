import {
  LoadingSpinner,
  Tabs,
  TabsContent,
  TabsList,
  TabsTrigger,
} from "../../components/ui";
import ConcentrationTab from "./ConcentrationTab";
import LeaderboardTab from "./LeaderboardTab";
import QualificationTab from "./QualificationTab";
import RelatedPartyTab from "./RelatedPartyTab";
import {
  TAB_CONCENTRATION,
  TAB_LEADERBOARD,
  TAB_QUALIFICATION,
  TAB_RELATED,
} from "./tabIds";

function TabTriggers() {
  return (
    <TabsList className="h-auto flex-wrap">
      <TabsTrigger value={TAB_LEADERBOARD}>绩效红黑榜</TabsTrigger>
      <TabsTrigger value={TAB_QUALIFICATION}>资质到期提醒</TabsTrigger>
      <TabsTrigger value={TAB_CONCENTRATION}>前五大集中度</TabsTrigger>
      <TabsTrigger value={TAB_RELATED}>关联方核查</TabsTrigger>
    </TabsList>
  );
}

function TabPanels(props) {
  return (
    <>
      <TabsContent value={TAB_LEADERBOARD}>
        <LeaderboardTab
          data={props.leaderboard}
          evaluating={props.evaluating}
          onEvaluate={props.onEvaluate}
        />
      </TabsContent>
      <TabsContent value={TAB_QUALIFICATION}>
        <QualificationTab data={props.alerts} />
      </TabsContent>
      <TabsContent value={TAB_CONCENTRATION}>
        <ConcentrationTab data={props.concentration} />
      </TabsContent>
      <TabsContent value={TAB_RELATED}>
        <RelatedPartyTab
          related={props.related}
          anomalies={props.anomalies}
          exporting={props.exporting}
          onExport={props.onExport}
        />
      </TabsContent>
    </>
  );
}

export default function BoardTabs(props) {
  return (
    <Tabs value={props.tab} onValueChange={props.onTabChange}>
      <TabTriggers />
      {props.loading ? (
        <div className="flex items-center gap-2 py-10 text-slate-300">
          <LoadingSpinner className="h-5 w-5" />
          <span>正在加载...</span>
        </div>
      ) : (
        <TabPanels {...props} />
      )}
    </Tabs>
  );
}
