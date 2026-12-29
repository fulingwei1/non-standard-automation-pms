import { useEffect, useMemo, useState } from "react";
import TabbedCenterPage from "../components/layout/TabbedCenterPage";
import { usePermission } from "../hooks/usePermission";
import { performanceLoopApi } from "../services/api/performanceLoop";
import PerformanceManagement from "./PerformanceManagement";
import PerformanceContract from "./PerformanceContract";
import EvaluationWeightConfig from "./EvaluationWeightConfig";
import PerformanceLoopSettings from "./PerformanceLoop/Settings";
import GoalAlignment from "./PerformanceLoop/GoalAlignment";
import Coaching from "./PerformanceLoop/Coaching";
import Calibration from "./PerformanceLoop/Calibration";
import InterviewPIP from "./PerformanceLoop/InterviewPIP";

const DEFAULT_LOOP_SETTINGS = {
  enabled: false,
  goal_alignment_enabled: false,
  coaching_enabled: false,
  forced_distribution_enabled: false,
  interview_pip_enabled: false,
};

function buildLoopTabs(loopSettings, hasPermission) {
  const items = [];
  const canConfigLoop =
    hasPermission("performance:loop:config") || hasPermission("performance:manage");
  if (canConfigLoop) {
    items.push({
      value: "loop-settings",
      label: "闭环设置",
      permissionAny: ["performance:loop:config", "performance:manage"],
      render: () => <PerformanceLoopSettings />,
    });
  }
  if (!loopSettings.enabled) return items;
  if (loopSettings.goal_alignment_enabled) {
    items.push({
      value: "goal-alignment",
      label: "目标对齐",
      permissionAny: ["performance:goal:read", "performance:manage"],
      render: () => <GoalAlignment />,
    });
  }
  if (loopSettings.coaching_enabled) {
    items.push({
      value: "coaching",
      label: "过程辅导",
      permissionAny: ["performance:coaching:read", "performance:manage"],
      render: () => <Coaching />,
    });
  }
  if (loopSettings.forced_distribution_enabled) {
    items.push({
      value: "calibration",
      label: "强制分布",
      permissionAny: ["performance:distribution:manage", "performance:manage"],
      render: () => <Calibration />,
    });
  }
  if (loopSettings.interview_pip_enabled) {
    items.push({
      value: "interview-pip",
      label: "面谈PIP",
      permissionAny: [
        "performance:interview:read",
        "performance:pip:manage",
        "performance:manage",
      ],
      render: () => <InterviewPIP />,
    });
  }
  return items;
}

export default function PerformanceCenter() {
  const { hasPermission } = usePermission();
  const [loopSettings, setLoopSettings] = useState(DEFAULT_LOOP_SETTINGS);

  useEffect(() => {
    let cancelled = false;
    const loadSettings = () => {
      performanceLoopApi
        .getSettings()
        .then((res) => {
          if (!cancelled) {
            setLoopSettings({ ...DEFAULT_LOOP_SETTINGS, ...(res.data || {}) });
          }
        })
        .catch((error) => {
          console.error("加载绩效闭环设置失败:", error);
        });
    };
    loadSettings();
    const onChanged = (event) => {
      if (event?.detail) {
        setLoopSettings({ ...DEFAULT_LOOP_SETTINGS, ...event.detail });
      } else {
        loadSettings();
      }
    };
    window.addEventListener("performance-loop-settings-changed", onChanged);
    return () => {
      cancelled = true;
      window.removeEventListener("performance-loop-settings-changed", onChanged);
    };
  }, []);

  const tabs = useMemo(() => {
    const items = [
      {
        value: "management",
        label: "绩效管理",
        permission: "performance:manage",
        render: () => <PerformanceManagement />,
      },
      {
        value: "contract",
        label: "绩效合约",
        permission: "performance:manage",
        render: () => <PerformanceContract />,
      },
      {
        value: "config",
        label: "评价配置",
        permission: "evaluation:config:manage",
        render: () => <EvaluationWeightConfig />,
      },
    ];
    return items.concat(buildLoopTabs(loopSettings, hasPermission));
  }, [hasPermission, loopSettings]);

  return (
    <TabbedCenterPage
      tabs={tabs}
      showHeader={false}
      defaultTab="management"
    />
  );
}
