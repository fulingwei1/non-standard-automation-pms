/**
 * Alert Statistics (Refactored)
 * 告警统计分析页面 (重构版本)
 */

import { useState, useEffect, useMemo } from "react";
import { motion } from "framer-motion";
import {
  BarChart3,
  TrendingUp,
  AlertTriangle,
  Download,
  Filter,
  FileText,
  RefreshCw,
  Shield,
  Activity } from
"lucide-react";

import {
  Card,
  Button,
  Input,
  Select,
  Space,
  Tag,
  Row,
  Col,
  Typography,
  Tabs,
  message } from
"antd";

// 导入拆分后的组件
import {
  AlertOverview,
  AlertTrendAnalysis,
  AlertDistribution,
  AlertPerformance,
  AlertDetails } from
'../components/alert-statistics';

import {
  ALERT_TYPES,
  ALERT_LEVELS,
  ALERT_STATUS,
  DEFAULT_FILTERS } from
'@/lib/constants/alert';

import { alertApi } from '@/services/api/alerts';
import {
  buildAlertListParams,
  normalizeAlertList,
} from '@/utils/alertFieldMapper';

const { Title, Text } = Typography;

const AlertStatistics = () => {
  // 状态管理
  const [loading, setLoading] = useState(false);
  const [alerts, setAlerts] = useState([]);
  const [activeTab, setActiveTab] = useState('overview');
  const [filters, setFilters] = useState(DEFAULT_FILTERS);
  const [searchText, setSearchText] = useState('');

  // API数据
  const [dashboardData, setDashboardData] = useState({
    alerts: [],
    metrics: { avgResolutionTime: 0, escalationRate: 0, falsePositiveRate: 0 },
    trend: { direction: 'down', percentage: 0 }
  });

  // 数据加载
  useEffect(() => {
    loadData();
  }, [activeTab, filters]);

  const loadData = async () => {
    setLoading(true);
    try {
      const [alertsRes, dashboardRes] = await Promise.all([
        alertApi.list(buildAlertListParams({
          target_type: filters.type,
          alert_level: filters.level,
          status: filters.status,
        })),
        alertApi.dashboard(),
      ]);
      const alertsList = normalizeAlertList(
        alertsRes.data?.items || alertsRes.data?.items || alertsRes.data || [],
      );
      setAlerts(alertsList);
      const db = dashboardRes.data || {};
      setDashboardData({
        alerts: alertsList,
        metrics: {
          avgResolutionTime: db.avg_resolution_time ?? db.avgResolutionTime ?? 0,
          escalationRate: db.escalation_rate ?? db.escalationRate ?? 0,
          falsePositiveRate: db.false_positive_rate ?? db.falsePositiveRate ?? 0,
        },
        trend: {
          direction: db.trend_direction ?? db.trend?.direction ?? 'down',
          percentage: db.trend_percentage ?? db.trend?.percentage ?? 0,
        },
      });
    } catch (_error) {
      message.error('加载告警数据失败');
    } finally {
      setLoading(false);
    }
  };

  // 过滤数据
  const filteredAlerts = useMemo(() => {
    return (alerts || []).filter((alert) => {
      const searchLower = (searchText || "").toLowerCase();
    const matchesSearch = !searchText ||
      (alert.alert_title || alert.title || "").toLowerCase().includes(searchLower) ||
      (alert.alert_content || alert.description || "").toLowerCase().includes(searchLower);

      const matchesType = !filters.type || (alert.target_type || alert.type) === filters.type;
      const matchesLevel = !filters.level || (alert.alert_level || alert.level) === filters.level;
      const matchesStatus = !filters.status || alert.status === filters.status;

      return matchesSearch && matchesType && matchesLevel && matchesStatus;
    });
  }, [alerts, searchText, filters]);

  const handleRefresh = () => {
    loadData();
  };

  const handleConfigureRules = () => {
    setActiveTab('details');
  };

  const tabItems = [
  {
    key: 'overview',
    tab:
    <span>
          <BarChart3 size={16} />
          概览分析
    </span>,

    content: <AlertOverview data={dashboardData} loading={loading} onNavigate={setActiveTab} />
  },
  {
    key: 'trend',
    tab:
    <span>
          <TrendingUp size={16} />
          趋势分析
    </span>,

    content: <AlertTrendAnalysis alerts={filteredAlerts} loading={loading} />
  },
  {
    key: 'distribution',
    tab:
    <span>
          <Filter size={16} />
          分布分析
    </span>,

    content: <AlertDistribution alerts={filteredAlerts} loading={loading} />
  },
  {
    key: 'performance',
    tab:
    <span>
          <Activity size={16} />
          性能指标
    </span>,

    content: <AlertPerformance data={dashboardData} loading={loading} />
  },
  {
    key: 'details',
    tab:
    <span>
          <FileText size={16} />
          详细列表 ({filteredAlerts.length})
    </span>,

    content: <AlertDetails alerts={filteredAlerts} loading={loading} />
  }];


  return (
    <motion.div
      initial={{ opacity: 0 }}
      animate={{ opacity: 1 }}
      transition={{ duration: 0.5 }}
      className="alert-statistics-container"
      style={{ padding: '24px', background: '#f5f5f5', minHeight: '100vh' }}>

      {/* 页面头部 */}
      <div className="page-header" style={{ marginBottom: '24px' }}>
        <div className="header-content" style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
          <div>
            <Title level={2} style={{ margin: 0 }}>
              <AlertTriangle className="inline-block mr-2" />
              告警统计分析
            </Title>
            <Text type="secondary">
              系统告警监控、统计分析、性能指标
            </Text>
          </div>
          <Space>
            <Button
              icon={<Shield size={16} />}
              onClick={handleConfigureRules}>

              配置规则
            </Button>
            <Button
              icon={<RefreshCw size={16} />}
              onClick={handleRefresh}>

              刷新
            </Button>
            <Button
              icon={<Download size={16} />}>

              导出报表
            </Button>
          </Space>
        </div>
      </div>

      {/* 搜索和过滤器 */}
      <Card className="mb-4">
        <Row gutter={[16, 16]}>
          <Col xs={24} md={12}>
            <Input
              placeholder="搜索告警标题、描述..."
              prefix={<Filter size={16} />}
              value={searchText}
              onChange={(e) => setSearchText(e.target.value)}
              allowClear />

          </Col>
          <Col xs={24} md={12}>
            <Space>
              <Select
                placeholder="告警类型"
                value={filters.type || undefined}
                onChange={(value) => setFilters({ ...filters, type: value })}
                style={{ width: 120 }}
                allowClear>

                {Object.entries(ALERT_TYPES).map(([key, type]) =>
                <Select.Option key={key} value={key}>
                    {type.icon} {type.label}
                </Select.Option>
                )}
              </Select>
              <Select
                placeholder="告警级别"
                value={filters.level || undefined}
                onChange={(value) => setFilters({ ...filters, level: value })}
                style={{ width: 100 }}
                allowClear>

                {Object.entries(ALERT_LEVELS).map(([key, level]) =>
                <Select.Option key={key} value={key}>
                    <Tag color={level.color}>{level.label}</Tag>
                </Select.Option>
                )}
              </Select>
              <Select
                placeholder="状态"
                value={filters.status || undefined}
                onChange={(value) => setFilters({ ...filters, status: value })}
                style={{ width: 100 }}
                allowClear>

                {Object.entries(ALERT_STATUS).map(([key, status]) =>
                <Select.Option key={key} value={key}>
                    <Tag color={status.color}>{status.label}</Tag>
                </Select.Option>
                )}
              </Select>
            </Space>
          </Col>
        </Row>
      </Card>

      {/* 主要内容区域 */}
      <Card>
        <Tabs
          activeKey={activeTab}
          onChange={setActiveTab}
          type="card"
          size="large"
          items={(tabItems || []).map((item) => ({
            key: item.key,
            label: item.tab,
            children: item.content,
          }))}
        />
      </Card>
    </motion.div>);

};

export default AlertStatistics;
