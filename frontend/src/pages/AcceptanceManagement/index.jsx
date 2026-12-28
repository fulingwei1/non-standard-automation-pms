/**
 * Acceptance Management (客户验收管理 FAT/SAT)
 * 验收记录管理 - 检查清单 + 问题追踪 + 签收
 *
 * Orchestrator — composes sub-components; owns no direct state.
 */

import { motion } from "framer-motion";
import { ClipboardCheck } from "lucide-react";
import { useNavigate } from "react-router-dom";

import { PageHeader } from "../../components/layout";

import useAcceptanceManagement from "./useAcceptanceManagement";
import StatsCards from "./StatsCards";
import FilterBar from "./FilterBar";
import RecordsTable from "./RecordsTable";
import CreateFormDialog from "./CreateFormDialog";
import DetailDialog from "./DetailDialog";

const AcceptanceManagement = () => {
  const navigate = useNavigate();
  const {
    loading,
    projects,
    stats,
    filteredRecords,
    page, pages, setPage, loadError,
    searchText,
    setSearchText,
    filters,
    setFilters,
    showCreateDialog,
    setShowCreateDialog,
    selectedRecord,
    showDetailDialog,
    setShowDetailDialog,
    handleCreate,
    handleViewDetail,
    handleStart,
    loadRecords,
  } = useAcceptanceManagement();

  return (
    <motion.div
      initial={{ opacity: 0 }}
      animate={{ opacity: 1 }}
      transition={{ duration: 0.5 }}
      className="p-2 md:p-6 bg-slate-900 min-h-screen"
    >
      {/* 页面头部 */}
      <PageHeader
        icon={ClipboardCheck}
        title="验收管理"
        description="出厂验收、现场验收与终验"
      />

      {/* 统计卡片 */}
      {!loadError && !loading && <StatsCards stats={stats} />}

      {/* 搜索和筛选 */}
      <FilterBar
        searchText={searchText}
        setSearchText={setSearchText}
        filters={filters}
        setFilters={setFilters}
        onCreate={() => setShowCreateDialog(true)}
        onRefresh={loadRecords}
      />

      {/* 数据表格 */}
      {loadError ? (
        <p role="alert" className="text-amber-400">验收数据加载失败，请刷新重试。</p>
      ) : <RecordsTable
        loading={loading}
        filteredRecords={filteredRecords}
        onViewDetail={handleViewDetail}
        onStart={handleStart}
        onExecute={(id) => navigate(`/acceptance-orders/${id}/execute`)}
      />}
      {pages > 1 && !loadError && (
        <nav aria-label="验收记录分页" className="mt-4 flex flex-wrap items-center justify-end gap-3 text-sm text-slate-200">
          <button disabled={loading || page <= 1} onClick={() => setPage(page - 1)} className="disabled:opacity-40">上一页</button>
          <span>第 {page} / {pages} 页，共 {stats.total} 条</span>
          <button disabled={loading || page >= pages} onClick={() => setPage(page + 1)} className="disabled:opacity-40">下一页</button>
        </nav>
      )}

      {/* 创建对话框 */}
      <CreateFormDialog
        open={showCreateDialog}
        onOpenChange={setShowCreateDialog}
        projects={projects}
        onSubmit={handleCreate}
      />

      {/* 详情对话框 */}
      <DetailDialog
        open={showDetailDialog}
        onOpenChange={setShowDetailDialog}
        record={selectedRecord}
      />
    </motion.div>
  );
};

export default AcceptanceManagement;
