import { motion } from 'framer-motion';
import { BarChart3, Clock, Users, AlertTriangle, Shield, FileSearch, Database } from 'lucide-react';
import { useDeployMode } from '../../hooks/useDeployMode';

const FULL_FEATURES = [
  { icon: BarChart3, title: "实时进度追踪", desc: "甘特图、看板多视图" },
  { icon: Clock, title: "智能工时管理", desc: "自动统计、负荷预警" },
  { icon: Users, title: "团队高效协作", desc: "任务分配、实时同步" },
  { icon: AlertTriangle, title: "AI 智能预警", desc: "风险识别、提前预警" },
];

const IPO_FEATURES = [
  { icon: Database, title: "ERP 外挂接入", desc: "金蝶 / 用友 / CSV 清洗" },
  { icon: FileSearch, title: "AI 证据关联", desc: "扫描件识别与勾稽" },
  { icon: Shield, title: "四大循环底稿", desc: "一键 ZIP 迎检归档" },
  { icon: Users, title: "中介只读审计", desc: "水印令牌安全外发" },
];

export default function FeatureShowcase() {
  const { isIpoStandalone, brandName } = useDeployMode();
  const features = isIpoStandalone ? IPO_FEATURES : FULL_FEATURES;

  return (
    <div className="hidden lg:flex flex-col justify-between flex-1 max-w-[580px] p-12 text-white">
      <motion.div
        initial={{ opacity: 0, y: 30 }}
        animate={{ opacity: 1, y: 0 }}
        transition={{ duration: 0.8, delay: 0.2 }}
      >
        <div className="inline-flex items-center gap-2 px-4 py-2 rounded-full bg-white/10 backdrop-blur-md border border-white/10 mb-8">
          <span className="w-2 h-2 rounded-full bg-emerald-500 animate-pulse" />
          <span className="text-sm font-medium">
            {isIpoStandalone ? brandName : "项目进度管理系统"}
          </span>
        </div>

        {isIpoStandalone ? (
          <>
            <h1 className="text-4xl font-bold leading-tight mb-6">
              AI IPO 合规<br />
              <span className="text-gradient-primary">尽调外挂平台</span>
            </h1>
            <p className="text-lg text-slate-400 mb-12 max-w-md">
              面向已有 ERP/MES 的硬科技制造企业，独立外挂完成合规核查、证据关联与迎检底稿。
            </p>
          </>
        ) : (
          <>
            <h1 className="text-5xl font-bold leading-tight mb-6">
              让每个项目<br />
              <span className="text-gradient-primary">尽在掌控</span>
            </h1>
            <p className="text-lg text-slate-400 mb-12 max-w-md">
              专为非标自动化设备企业打造的智能项目管理平台，实现项目全生命周期的精细化管控。
            </p>
          </>
        )}

        <div className="space-y-5">
          {features.map((feature, i) => (
            <motion.div
              key={feature.title}
              initial={{ opacity: 0, x: -20 }}
              animate={{ opacity: 1, x: 0 }}
              transition={{ duration: 0.5, delay: 0.4 + i * 0.1 }}
              className="flex items-start gap-4"
            >
              <div className="p-3 rounded-xl bg-primary/15 border border-primary/25">
                <feature.icon className="h-5 w-5 text-primary" />
              </div>
              <div>
                <h4 className="font-semibold mb-1">{feature.title}</h4>
                <p className="text-sm text-slate-500">{feature.desc}</p>
              </div>
            </motion.div>
          ))}
        </div>

        <motion.div
          initial={{ opacity: 0 }}
          animate={{ opacity: 1 }}
          transition={{ duration: 0.6, delay: 0.8 }}
        >
          <p className="text-sm text-slate-500 mt-10">
            {isIpoStandalone ? (
              <>面向半导体、机器人、汽车电子与智能硬件企业的 IPO 合规外挂</>
            ) : (
              <>
                受到 <span className="text-white font-medium">200+</span>{" "}
                家企业的信赖
              </>
            )}
          </p>
        </motion.div>
      </motion.div>
    </div>
  );
}
