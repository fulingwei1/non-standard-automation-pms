import { useCallback, useEffect, useState } from "react";
import { rdPrototypeApi, rdPrototypeSummaryApi } from "../../../services/api";

export function useRdPrototypeLedger() {
  const [loading, setLoading] = useState(false);
  const [items, setItems] = useState([]);
  const [total, setTotal] = useState(0);
  const [page, setPage] = useState(1);
  const [keyword, setKeyword] = useState("");
  const [statusFilter, setStatusFilter] = useState("all");
  const [detail, setDetail] = useState(null);
  const [summary, setSummary] = useState([]);
  const [formOpen, setFormOpen] = useState(false);
  const [statusOpen, setStatusOpen] = useState(false);

  const fetchList = useCallback(async () => {
    setLoading(true);
    try {
      const params = { page, page_size: 20 };
      if (keyword) params.keyword = keyword;
      if (statusFilter && statusFilter !== "all") params.status = statusFilter;
      const res = await rdPrototypeApi.list(params);
      const data = res.data || res;
      setItems(data.items || []);
      setTotal(data.total || 0);
    } catch (err) {
      console.error("Failed to load prototypes:", err);
      setItems([]);
      setTotal(0);
    } finally {
      setLoading(false);
    }
  }, [page, keyword, statusFilter]);

  const fetchSummary = useCallback(async () => {
    try {
      const res = await rdPrototypeSummaryApi.get();
      const data = res.data || res;
      setSummary(data.items || []);
    } catch (err) {
      console.error("Failed to load summary:", err);
      setSummary([]);
    }
  }, []);

  useEffect(() => {
    fetchList();
  }, [fetchList]);

  useEffect(() => {
    fetchSummary();
  }, [fetchSummary]);

  const openDetail = async (id) => {
    try {
      const res = await rdPrototypeApi.get(id);
      setDetail(res.data || res);
    } catch (err) {
      console.error("Failed to load prototype detail:", err);
      alert("加载样机详情失败");
    }
  };

  const handleCreate = async (payload) => {
    await rdPrototypeApi.create(payload);
    setFormOpen(false);
    await fetchList();
    await fetchSummary();
  };

  const handleChangeStatus = async (id, payload) => {
    await rdPrototypeApi.changeStatus(id, payload);
    setStatusOpen(false);
    await fetchList();
    if (detail?.id === id) await openDetail(id);
    await fetchSummary();
  };

  const handleExport = async (format) => {
    const params = {};
    if (keyword) params.keyword = keyword;
    if (statusFilter && statusFilter !== "all") params.status = statusFilter;
    const res =
      format === "excel"
        ? await rdPrototypeApi.exportExcel(params)
        : await rdPrototypeApi.exportCsv(params);
    const blob = new Blob([res.data], {
      type:
        format === "excel"
          ? "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
          : "text/csv",
    });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = format === "excel" ? "rd_prototypes.xlsx" : "rd_prototypes.csv";
    a.click();
    URL.revokeObjectURL(url);
  };

  return {
    loading,
    items,
    total,
    page,
    setPage,
    keyword,
    setKeyword,
    statusFilter,
    setStatusFilter,
    detail,
    setDetail,
    summary,
    formOpen,
    setFormOpen,
    statusOpen,
    setStatusOpen,
    fetchList,
    openDetail,
    handleCreate,
    handleChangeStatus,
    handleExport,
  };
}
