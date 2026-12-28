/**
 * Acceptance Management — custom hook encapsulating all state and data logic
 */

import { useState, useEffect, useCallback, useRef } from "react";

import { toast } from "../../components/ui";
import { acceptanceApi } from "../../services/api/acceptance";
import { projectApi } from "../../services/api/projects";

const EMPTY_STATS = { total: 0, passed: 0, conditional: 0, failed: 0, pending: 0 };

const useAcceptanceManagement = () => {
  const [loading, setLoading] = useState(false);
  const [projects, setProjects] = useState([]);
  const [records, setRecords] = useState([]);
  const [stats, setStats] = useState(EMPTY_STATS);
  const [searchText, setSearchText] = useState("");
  const [query, setQuery] = useState({ page: 1, keyword: "", filters: { type: "", status: "" } });
  const { page, keyword, filters } = query;
  const [pages, setPages] = useState(0);
  const [loadError, setLoadError] = useState(false);
  const requestId = useRef(0);
  const setPage = (next) => setQuery(q => ({ ...q, page: next }));
  const setFilters = (next) => setQuery(q => ({ ...q, page: 1, filters: next }));
  useEffect(() => {
    const timer = setTimeout(() => {
      const term = searchText.trim();
      setQuery(q => term === q.keyword ? q : { ...q, keyword: term, page: 1 });
    }, 250);
    return () => clearTimeout(timer);
  }, [searchText]);
  const [showCreateDialog, setShowCreateDialog] = useState(false);
  const [selectedRecord, setSelectedRecord] = useState(null);
  const [showDetailDialog, setShowDetailDialog] = useState(false);

  // 加载项目列表
  useEffect(() => {
    loadProjects();
  }, []);

  const loadProjects = async () => {
    try {
      const res = await projectApi.list({ page: 1, page_size: 200 });
      const items = res?.data?.items || res?.data || [];
      setProjects(items);
    } catch (_err) {
      setProjects([]);
    }
  };

  // 筛选和统计都在分页前完成。较早的慢响应不能覆盖新筛选结果。
  const loadRecords = useCallback(async () => {
    const id = ++requestId.current;
    setLoading(true);
    setLoadError(false);
    try {
      const params = { page, page_size: 100 };
      if (keyword) params.keyword = keyword;
      if (filters.type) params.acceptance_type = filters.type;
      if (filters.status) params.status = filters.status;
      const { data } = await acceptanceApi.list(params);
      if (id !== requestId.current) return;
      if (!data.stats || !Array.isArray(data.items)) {
        throw new Error("验收统计数据缺失");
      }
      const last = Math.max(1, data.pages);
      if (page > last) {
        setQuery(q => ({ ...q, page: last }));
        return;
      }
      setPages(data.pages);
      setRecords(data.items);
      setStats({ ...data.stats, total: data.total });
    } catch {
      if (id !== requestId.current) return;
      setLoadError(true);
      setRecords([]);
      setPages(0);
      toast.error("加载验收记录失败");
    } finally {
      if (id === requestId.current) setLoading(false);
    }
  }, [page, keyword, filters]);

  useEffect(() => {
    loadRecords();
    return () => { requestId.current += 1; };
  }, [loadRecords]);

  const handleCreate = async (formData) => {
    try {
      await acceptanceApi.create(formData);
      toast.success("创建成功");
      setShowCreateDialog(false);
      loadRecords();
    } catch (_err) {
      toast.error("创建失败");
    }
  };

  const handleViewDetail = async (id) => {
    try {
      const res = await acceptanceApi.detail(id);
      setSelectedRecord(res?.data || res);
      setShowDetailDialog(true);
    } catch (_err) {
      toast.error("加载详情失败");
    }
  };

  const handleStart = async (id) => {
    try {
      await acceptanceApi.orders.start(id, { location: "" });
      toast.success("验收已开始");
      loadRecords();
    } catch (err) {
      toast.error(err?.response?.data?.detail || "开始验收失败");
    }
  };

  return {
    loading,
    projects,
    stats,
    filteredRecords: records,
    page,
    pages,
    setPage,
    loadError,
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
  };
};

export default useAcceptanceManagement;
