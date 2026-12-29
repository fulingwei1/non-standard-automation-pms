/**
 * 售后服务中心
 * 功能：客户反馈 / 维修保养 / 技术支持工单 / 质保与备件成本
 */
import { useState, useEffect } from 'react';
import { useParams } from 'react-router-dom';
import { Card, CardContent, CardHeader, CardTitle, Table, Badge, Tabs, TabsContent, TabsList, TabsTrigger, Button } from '@/components/ui';
import { api } from '../../services/api';

const asList = (payload) => {
  if (Array.isArray(payload)) return payload;
  if (Array.isArray(payload?.items)) return payload.items;
  if (Array.isArray(payload?.data?.items)) return payload.data.items;
  if (Array.isArray(payload?.data)) return payload.data;
  if (Array.isArray(payload?.formatted?.items)) return payload.formatted.items;
  if (Array.isArray(payload?.formatted)) return payload.formatted;
  return [];
};

const formatDateCell = (value) => {
  if (!value) return '-';
  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? '-' : date.toLocaleDateString();
};

const ticketSubject = (ticket) => ticket.subject || ticket.title || ticket.problem_desc || '-';
const ticketCategory = (ticket) => ticket.category || ticket.problem_type || '-';
const ticketPriority = (ticket) => ticket.priority || ticket.urgency || '-';
const ticketAssignee = (ticket) => ticket.assignee_name || ticket.assigned_to_name || '-';

export default function AfterSalesCenter() {
  const { projectId } = useParams();
  const [loading, setLoading] = useState(true);
  const [feedbacks, setFeedbacks] = useState([]);
  const [maintenance, setMaintenance] = useState([]);
  const [tickets, setTickets] = useState([]);
  const [warranties, setWarranties] = useState([]);
  const [spareParts, setSpareParts] = useState([]);
  const [warrantyCosts, setWarrantyCosts] = useState(null);

  useEffect(() => { loadData(); }, [projectId]);

  const loadData = async () => {
    try {
      setLoading(true);
      const [fbRes, mtRes, tkRes, wrRes, spRes, costRes] = await Promise.all([
        api.get(`/after-sales/projects/${projectId}/feedback`),
        api.get(`/after-sales/projects/${projectId}/maintenance`),
        api.get('/service/tickets', { params: { project_id: projectId } }),
        api.get(`/after-sales/projects/${projectId}/warranty`),
        api.get(`/after-sales/projects/${projectId}/spare-parts`),
        api.get(`/after-sales/projects/${projectId}/warranty-costs`),
      ]);
      setFeedbacks(asList(fbRes));
      setMaintenance(asList(mtRes));
      setTickets(asList(tkRes));
      setWarranties(asList(wrRes));
      setSpareParts(asList(spRes));
      setWarrantyCosts(costRes?.data || costRes || null);
    } catch (error) {
      console.error('加载失败:', error);
      setFeedbacks([]);
      setMaintenance([]);
      setTickets([]);
      setWarranties([]);
      setSpareParts([]);
      setWarrantyCosts(null);
    } finally { setLoading(false); }
  };

  const getStatusBadge = (status) => {
    const map = {
      PENDING: 'warning',
      PROCESSING: 'warning',
      ASSIGNED: 'warning',
      RESOLVED: 'success',
      CLOSED: 'default',
      OPEN: 'destructive',
      SCHEDULED: 'warning',
      COMPLETED: 'success',
      IN_PROGRESS: 'warning',
      ACTIVE: 'success',
      EXPIRED: 'destructive',
      IN_STOCK: 'success',
      LOW_STOCK: 'warning',
      OUT_OF_STOCK: 'destructive',
    };
    return <Badge variant={map[status] || 'default'}>{status}</Badge>;
  };

  const runAction = async (request) => {
    try {
      await request();
      await loadData();
    } catch (error) {
      console.error('操作失败:', error);
    }
  };

  const updateFeedbackStatus = (feedbackId, nextStatus, extra = {}) =>
    runAction(() => api.put(`/after-sales/projects/${projectId}/feedback/${feedbackId}`, null, {
      params: { status: nextStatus, ...extra },
    }));

  const updateMaintenanceStatus = (maintenanceId, nextStatus) =>
    runAction(() => api.put(`/after-sales/projects/${projectId}/maintenance/${maintenanceId}`, null, {
      params: { status: nextStatus },
    }));

  const updateTicketStatus = (ticketId, nextStatus) =>
    runAction(() => api.put(`/service/tickets/${ticketId}/status`, null, {
      params: { status: nextStatus },
    }));

  const closeTicket = (ticket) =>
    runAction(() => api.put(`/service/tickets/${ticket.id}/close`, {
      solution: ticket.solution || ticket.problem_desc || ticket.subject || '售后中心关闭',
    }));

  if (loading) return <div className="p-6">加载中...</div>;

  const underWarrantyCount = warranties.filter((item) => item.is_under_warranty).length;

  return (
    <div className="p-6">
      <h1 className="text-2xl font-bold mb-6">售后服务中心</h1>

      <div className="grid grid-cols-2 md:grid-cols-5 gap-4 mb-6">
        <Card><CardHeader><CardTitle className="text-sm">客户反馈</CardTitle></CardHeader><CardContent><div className="text-2xl font-bold">{feedbacks.length}</div></CardContent></Card>
        <Card><CardHeader><CardTitle className="text-sm">维修保养</CardTitle></CardHeader><CardContent><div className="text-2xl font-bold">{maintenance.length}</div></CardContent></Card>
        <Card><CardHeader><CardTitle className="text-sm">支持工单</CardTitle></CardHeader><CardContent><div className="text-2xl font-bold">{tickets.length}</div></CardContent></Card>
        <Card><CardHeader><CardTitle className="text-sm">在保记录</CardTitle></CardHeader><CardContent><div className="text-2xl font-bold text-emerald-600">{underWarrantyCount}</div></CardContent></Card>
        <Card><CardHeader><CardTitle className="text-sm">待处理</CardTitle></CardHeader><CardContent><div className="text-2xl font-bold text-red-600">{feedbacks.filter(f => f.status === 'PENDING').length + tickets.filter(t => ['PENDING', 'OPEN', 'ASSIGNED'].includes(t.status)).length}</div></CardContent></Card>
      </div>

      <Tabs defaultValue="feedback">
        <TabsList>
          <TabsTrigger value="feedback">客户反馈</TabsTrigger>
          <TabsTrigger value="maintenance">维修保养</TabsTrigger>
          <TabsTrigger value="tickets">支持工单</TabsTrigger>
          <TabsTrigger value="warranty">质保与成本</TabsTrigger>
          <TabsTrigger value="spares">备品备件</TabsTrigger>
        </TabsList>

        <TabsContent value="feedback">
          <Card><CardHeader><CardTitle>客户反馈列表</CardTitle></CardHeader><CardContent>
            {feedbacks.length === 0 ? <div className="text-center py-8 text-gray-500">暂无反馈</div> : (
              <Table><thead><tr><th>类型</th><th>内容</th><th>优先级</th><th>状态</th><th>处理人</th><th>创建时间</th><th>操作</th></tr></thead>
                <tbody>{feedbacks.map(f => (
                  <tr key={f.id}><td>{f.feedback_type}</td><td>{f.feedback_content?.substring(0, 50)}</td><td>{f.priority}</td><td>{getStatusBadge(f.status)}</td><td>{f.assignee_name || '-'}</td><td>{formatDateCell(f.created_at)}</td><td className="space-x-2">{f.status === 'PENDING' && <Button size="sm" variant="outline" onClick={() => updateFeedbackStatus(f.id, 'PROCESSING')}>开始处理</Button>}{f.status === 'PROCESSING' && <Button size="sm" variant="success" onClick={() => updateFeedbackStatus(f.id, 'RESOLVED', { resolution: '已处理' })}>标记解决</Button>}{f.status === 'RESOLVED' && <Button size="sm" variant="secondary" onClick={() => updateFeedbackStatus(f.id, 'CLOSED')}>关闭反馈</Button>}</td></tr>
                ))}</tbody></Table>
            )}
          </CardContent></Card>
        </TabsContent>

        <TabsContent value="maintenance">
          <Card><CardHeader><CardTitle>维修保养记录</CardTitle></CardHeader><CardContent>
            {maintenance.length === 0 ? <div className="text-center py-8 text-gray-500">暂无记录</div> : (
              <Table><thead><tr><th>保养类型</th><th>保养内容</th><th>计划日期</th><th>状态</th><th>技术员</th><th>操作</th></tr></thead>
                <tbody>{maintenance.map(m => (
                  <tr key={m.id}><td>{m.maintenance_type}</td><td>{m.maintenance_content?.substring(0, 50)}</td><td>{m.scheduled_date}</td><td>{getStatusBadge(m.status)}</td><td>{m.technician_name || '-'}</td><td className="space-x-2">{m.status === 'SCHEDULED' && <Button size="sm" variant="outline" onClick={() => updateMaintenanceStatus(m.id, 'IN_PROGRESS')}>开始保养</Button>}{m.status === 'IN_PROGRESS' && <Button size="sm" variant="success" onClick={() => updateMaintenanceStatus(m.id, 'COMPLETED')}>完成保养</Button>}</td></tr>
                ))}</tbody></Table>
            )}
          </CardContent></Card>
        </TabsContent>

        <TabsContent value="tickets">
          <Card><CardHeader><CardTitle>技术支持工单</CardTitle></CardHeader><CardContent>
            {tickets.length === 0 ? <div className="text-center py-8 text-gray-500">暂无工单</div> : (
              <Table><thead><tr><th>工单号</th><th>主题</th><th>故障分类</th><th>优先级</th><th>状态</th><th>处理人</th><th>创建时间</th><th>操作</th></tr></thead>
                <tbody>{tickets.map(t => (
                  <tr key={t.id}><td>{t.ticket_no}</td><td>{ticketSubject(t)}</td><td>{ticketCategory(t)}</td><td>{ticketPriority(t)}</td><td>{getStatusBadge(t.status)}</td><td>{ticketAssignee(t)}</td><td>{formatDateCell(t.created_at)}</td><td className="space-x-2">{t.status === 'PENDING' && <Button size="sm" variant="outline" onClick={() => updateTicketStatus(t.id, 'IN_PROGRESS')}>开始处理</Button>}{t.status === 'ASSIGNED' && <Button size="sm" variant="outline" onClick={() => updateTicketStatus(t.id, 'IN_PROGRESS')}>开始处理</Button>}{t.status === 'IN_PROGRESS' && <Button size="sm" variant="success" onClick={() => updateTicketStatus(t.id, 'RESOLVED')}>客户确认</Button>}{t.status === 'RESOLVED' && <Button size="sm" variant="secondary" onClick={() => closeTicket(t)}>结案复盘</Button>}</td></tr>
                ))}</tbody></Table>
            )}
          </CardContent></Card>
        </TabsContent>

        <TabsContent value="warranty">
          <div className="space-y-4">
            <Card><CardHeader><CardTitle>质保状态</CardTitle></CardHeader><CardContent>
              {warranties.length === 0 ? <div className="text-center py-8 text-gray-500">暂无质保记录</div> : (
                <Table><thead><tr><th>来源</th><th>开始</th><th>结束</th><th>月数</th><th>状态</th><th>在保</th><th>是否收费</th></tr></thead>
                  <tbody>{warranties.map((w, index) => (
                    <tr key={`${w.source}-${w.id ?? index}`}>
                      <td>{w.source}</td>
                      <td>{w.warranty_start || '-'}</td>
                      <td>{w.warranty_end || '-'}</td>
                      <td>{w.warranty_months ?? '-'}</td>
                      <td>{getStatusBadge(w.status)}</td>
                      <td>{w.is_under_warranty ? '是' : '否'}</td>
                      <td>{w.charge_required ? '过保收费' : '质保内免费'}</td>
                    </tr>
                  ))}</tbody></Table>
              )}
            </CardContent></Card>
            <Card><CardHeader><CardTitle>售后费用 / 收入归集（不影响项目毛利）</CardTitle></CardHeader><CardContent>
              {!warrantyCosts ? <div className="text-center py-8 text-gray-500">暂无台账数据</div> : (
                <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
                  <div>
                    <div className="text-sm text-gray-500">质保费用（期间费用）</div>
                    <div className="text-2xl font-semibold">{warrantyCosts.warranty_expense_total ?? 0}</div>
                  </div>
                  <div>
                    <div className="text-sm text-gray-500">过保费用支出</div>
                    <div className="text-2xl font-semibold">{warrantyCosts.after_sales_expense_total ?? 0}</div>
                  </div>
                  <div>
                    <div className="text-sm text-gray-500">过保服务费收入</div>
                    <div className="text-2xl font-semibold">{warrantyCosts.after_sales_revenue_total ?? warrantyCosts.billable_revenue_or_charge_total ?? 0}</div>
                  </div>
                </div>
              )}
            </CardContent></Card>
          </div>
        </TabsContent>

        <TabsContent value="spares">
          <Card><CardHeader><CardTitle>售后备品备件</CardTitle></CardHeader><CardContent>
            {spareParts.length === 0 ? <div className="text-center py-8 text-gray-500">暂无备件</div> : (
              <Table><thead><tr><th>编号</th><th>名称</th><th>库存</th><th>可用</th><th>单价</th><th>状态</th></tr></thead>
                <tbody>{spareParts.map((part) => (
                  <tr key={part.id}>
                    <td>{part.part_no}</td>
                    <td>{part.part_name}</td>
                    <td>{part.quantity}</td>
                    <td>{part.inventory_available_quantity ?? '-'}</td>
                    <td>{part.unit_price}</td>
                    <td>{getStatusBadge(part.status)}</td>
                  </tr>
                ))}</tbody></Table>
            )}
          </CardContent></Card>
        </TabsContent>
      </Tabs>
    </div>
  );
}
