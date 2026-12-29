/**
 * Customer Quote History Component
 * 客户报价历史组件（占位实现，保证页面可运行）
 */

import { useMemo } from 'react';
import { Card, Table, Tag } from 'antd';
import { TABLE_CONFIG, CHART_COLORS } from '@/lib/constants/customer360';

const QUOTE_STATUS_COLORS = {
  accepted: '#52c41a',
  rejected: '#ff4d4f',
  pending: '#faad14',
  expired: '#8c8c8c'
};

const CustomerQuoteHistory = ({ quotes = [], loading = false }) => {
  const columns = useMemo(() => {
    return [
      { title: '报价单号', dataIndex: 'quote_code', key: 'quote_code', width: 160,
        render: (value, record) => value || record.quote_id || record.id },
      { title: '日期', dataIndex: 'date', key: 'date', width: 120 },
      { title: '标题', dataIndex: 'title', key: 'title', ellipsis: true,
        render: (value, record) => value || record.quote_code || '-' },
      {
        title: '金额',
        dataIndex: 'total_price',
        key: 'total_price',
        width: 140,
        render: (value, record) => <span style={{ color: CHART_COLORS.PRIMARY }}>¥{Number(value ?? record.amount ?? 0).toLocaleString()}</span>
      },
      {
        title: '状态',
        dataIndex: 'status',
        key: 'status',
        width: 120,
        render: (status) => <Tag color={QUOTE_STATUS_COLORS[status] || '#1890ff'}>{status || '-'}</Tag>
      },
      { title: '有效期至', dataIndex: 'valid_until', key: 'valid_until', width: 120,
        render: (value, record) => value || record.validUntil || '-' }
    ];
  }, []);

  return (
    <Card title="报价历史" loading={loading}>
      <Table
        rowKey={(record) => record.quote_id || record.id}
        columns={columns}
        dataSource={quotes}
        pagination={TABLE_CONFIG.pagination}
        scroll={TABLE_CONFIG.scroll}
        size={TABLE_CONFIG.size}
      />
    </Card>
  );
};

export default CustomerQuoteHistory;

