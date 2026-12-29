/**
 * 账龄分析组件
 * 显示应收账款的账龄分布（与后端 aging_buckets 键对齐）
 */
import { Card, CardContent, Progress } from '../ui';
import { cn } from '../../lib/utils';
import { formatCurrency } from '@/lib/constants/finance';

const BUCKET_DEFS = [
  { key: 'not_due', label: '未到期', danger: false },
  { key: '0-30', label: '0-30天', danger: false },
  { key: '31-90', label: '31-90天', danger: false },
  { key: '91-180', label: '91-180天', danger: true },
  { key: '181-365', label: '181-365天', danger: true },
  { key: 'over_1y', label: '1年以上', danger: true },
];

function pickBucket(agingData, key) {
  const buckets = agingData?.aging_buckets || agingData || {};
  // 兼容旧前端键名
  const aliases = {
    'not_due': ['not_due', 'current'],
    '0-30': ['0-30', 'days_1_30', 'days_0_30'],
    '31-90': ['31-90', 'days_31_90', '31-60', '61-90', 'days_31_60', 'days_61_90'],
    '91-180': ['91-180', 'days_91_180', '90+', 'days_over_90'],
    '181-365': ['181-365', 'days_181_365'],
    'over_1y': ['over_1y', 'days_365_plus', '1y+'],
  };
  for (const alias of aliases[key] || [key]) {
    if (buckets[alias]) return buckets[alias];
  }
  return { count: 0, amount: 0 };
}

/**
 * @param {{ agingData: object }} props
 */
export default function AgingAnalysis({ agingData }) {
  if (!agingData) return null;

  const agingItems = BUCKET_DEFS.map((def) => ({
    ...def,
    ...pickBucket(agingData, def.key),
  }));

  const totalAmount =
    agingData.total_unpaid ??
    agingItems.reduce((sum, d) => sum + (d.amount || 0), 0);

  return (
    <div className="space-y-4">
      {(agingItems || []).map((item) => (
        <Card
          key={item.key}
          className={cn(
            'bg-slate-800/50 border',
            item.danger ? 'border-red-500/30' : 'border-slate-700/50'
          )}
        >
          <CardContent className="p-4">
            <div className="flex items-center justify-between">
              <div>
                <h4 className="text-white font-medium">{item.label}</h4>
                <p className="text-slate-400 text-sm">
                  {item.count || 0} 笔付款
                </p>
              </div>
              <div className="text-right">
                <div className="text-lg font-bold text-white">
                  {formatCurrency(item.amount || 0)}
                </div>
                <Progress
                  value={totalAmount > 0 ? ((item.amount || 0) / totalAmount) * 100 : 0}
                  className="w-24 h-2 mt-1"
                />
              </div>
            </div>
          </CardContent>
        </Card>
      ))}
    </div>
  );
}
