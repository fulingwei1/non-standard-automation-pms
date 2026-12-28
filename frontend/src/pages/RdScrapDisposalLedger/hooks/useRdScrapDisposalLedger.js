import { useCallback, useEffect, useState } from "react";
import { rdScrapApi } from "../../../services/api";

export function useRdScrapDisposalLedger() {
  const [loading, setLoading] = useState(false);
  const [items, setItems] = useState([]);
  const [total, setTotal] = useState(0);
  const [page, setPage] = useState(1);
  const [keyword, setKeyword] = useState("");
  const [statusFilter, setStatusFilter] = useState("all");
  const [detail, setDetail] = useState(null);
  const [formOpen, setFormOpen] = useState(false);

  const fetchList = useCallback(async () => {
    setLoading(true);
    try {
      const params = { page, page_size: 20 };
      if (keyword) params.keyword = keyword;
      if (statusFilter && statusFilter !== "all") params.status = statusFilter;
      const res = await rdScrapApi.list(params);
      const data = res.data || res;
      setItems(data.items || []);
      setTotal(data.total || 0);
    } catch (err) {
      console.error("Failed to load scraps:", err);
      setItems([]);
      setTotal(0);
    } finally {
      setLoading(false);
    }
  }, [page, keyword, statusFilter]);

  useEffect(() => {
    fetchList();
  }, [fetchList]);

  const openDetail = async (id) => {
    try {
      const res = await rdScrapApi.get(id);
      setDetail(res.data || res);
    } catch (err) {
      console.error("Failed to load scrap detail:", err);
      alert("加载报废单详情失败");
    }
  };

  const handleCreate = async (payload) => {
    await rdScrapApi.create(payload);
    setFormOpen(false);
    await fetchList();
  };

  const handleSubmit = async (id) => {
    await rdScrapApi.submit(id);
    await fetchList();
    if (detail?.id === id) await openDetail(id);
  };

  const handleApprove = async (id, approved, remark) => {
    await rdScrapApi.approve(id, { approved, approval_remark: remark });
    await fetchList();
    if (detail?.id === id) await openDetail(id);
  };

  const handleDispose = async (id, payload) => {
    await rdScrapApi.dispose(id, payload);
    await fetchList();
    if (detail?.id === id) await openDetail(id);
  };

  const handleExport = async (format) => {
    const params = {};
    if (keyword) params.keyword = keyword;
    if (statusFilter && statusFilter !== "all") params.status = statusFilter;
    const res =
      format === "excel"
        ? await rdScrapApi.exportExcel(params)
        : await rdScrapApi.exportCsv(params);
    const blob = new Blob([res.data], {
      type:
        format === "excel"
          ? "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
          : "text/csv",
    });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download =
      format === "excel" ? "rd_scrap_disposals.xlsx" : "rd_scrap_disposals.csv";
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
    formOpen,
    setFormOpen,
    fetchList,
    openDetail,
    handleCreate,
    handleSubmit,
    handleApprove,
    handleDispose,
    handleExport,
  };
}
