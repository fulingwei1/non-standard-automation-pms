import { useState, useEffect, useCallback, useRef } from "react";
import { timesheetApi, projectApi } from "../../../services/api";
import { getWeekDates, formatFullDate } from "../utils/dateUtils";
import { confirmAction } from "@/lib/confirmAction";
import {
  weeklyEntries,
  payload,
  rowTotal,
  timeError,
  indirect,
} from "../hours";

export function useTimesheet() {
  const [weekOffset, setWeekOffset] = useState(0),
    [entries, setEntries] = useState([]);
  const [loading, setLoading] = useState(false),
    [saving, setSaving] = useState(false),
    [projects, setProjects] = useState([]);
  const [showAddDialog, setShowAddDialog] = useState(false),
    [problem, setProblem] = useState(""),
    [message, setMessage] = useState("");
  const version = useRef(0),
    busy = useRef(false),
    changes = useRef(new Map());
  const weekDates = getWeekDates(weekOffset),
    weekStart = formatFullDate(weekDates[0]);
  const loadWeek = useCallback(async () => {
    const seq = ++version.current;
    setLoading(true);
    try {
      const r = await timesheetApi.getWeek({ week_start: weekStart });
      if (seq !== version.current) return;
      const lines = (r.data?.data || r.data)?.timesheets;
      if (!Array.isArray(lines)) throw Error();
      setEntries(weeklyEntries(lines));
      changes.current.clear();
    } catch (e) {
      if (seq === version.current) {
        setProblem(timeError(e));
        setEntries([]);
      }
    } finally {
      if (seq === version.current) setLoading(false);
    }
  }, [weekStart]);
  useEffect(() => {
    setProblem("");
    setMessage("");
    loadWeek();
    return () => {
      version.current++;
    };
  }, [loadWeek]);
  useEffect(() => {
    projectApi
      .myProjects({ page_size: 100, is_active: true })
      .then((r) => setProjects(r.data?.items || r.data?.data?.items || []))
      .catch(() => setProblem("无法加载交付项目，请核对项目权限。"));
  }, []);
  const dailyTotals = Object.fromEntries(
    weekDates.map((d) => {
      const key = formatFullDate(d);
      return [key, rowTotal(entries.map((e) => e.hours[key]))];
    }),
  );
  const weeklyTotal = rowTotal(Object.values(dailyTotals));
  const perform = async (fn) => {
    if (busy.current || loading) return false;
    busy.current = true;
    setSaving(true);
    setProblem("");
    setMessage("");
    try {
      await fn();
      await loadWeek();
      return true;
    } catch (e) {
      setProblem(e.userMessage || timeError(e));
      return false;
    } finally {
      busy.current = false;
      setSaving(false);
    }
  };
  const checkClean = () => {
    if (changes.current.size) {
      setProblem("本周有未保存的修改，请先保存草稿。");
      return false;
    }
    return true;
  };
  const handleAddEntry = (entry) =>
    perform(async () => {
      const items = Object.entries(entry.hours)
        .filter(([, h]) => Number(h) > 0)
        .map(([d, h]) => payload(entry, d, Number(h)));
      if (!items.length) throw { userMessage: "请至少填写一天工时。" };
      await timesheetApi.batchCreate({ timesheets: items });
      setMessage("已保存 " + items.length + " 条草稿");
      setShowAddDialog(false);
    });
  const handleHoursChange = (id, day, value) => {
    const entry = entries.find((e) => e.id === id);
    if (!entry || busy.current) return;
    const k = id + "-" + day;
    changes.current.set(k, { entry, day, value });
    setEntries((old) =>
      old.map((e) =>
        e.id === id ? { ...e, hours: { ...e.hours, [day]: value } } : e,
      ),
    );
    setMessage("修改尚未保存，请点击保存草稿。");
  };
  const handleSaveDraft = () =>
    perform(async () => {
      if (!changes.current.size) {
        setMessage("没有待保存的修改");
        return;
      }
      const edits = [];
      for (const { entry, day, value } of changes.current.values()) {
        const n = Number(value);
        if (
          !Number.isFinite(n) ||
          n < 0 ||
          n > 24 ||
          !/^\d*(?:\.\d{0,2})?$/.test(value)
        )
          throw { userMessage: "每天工时应在 0 到 24 之间，最多两位小数。" };
        const id = entry.timesheet_map[day];
        if (id || n) edits.push({ id: id || null, ...payload(entry, day, n) });
      }
      if (
        edits.some((t) => t.id && !t.work_hours) &&
        !(await confirmAction("清空已有工时将删除相应草稿，是否确认？"))
      )
        throw { userMessage: "未保存修改" };
      if (edits.length) await timesheetApi.saveWeek({ items: edits });
      changes.current.clear();
      setMessage("本周草稿已保存");
    });
  const handleDeleteEntry = async (id) => {
    if (!checkClean()) return;
    const e = entries.find((row) => row.id === id);
    if (
      !e ||
      !(await confirmAction(
        "确认删除该行的 " + e.timesheet_ids.length + " 条草稿？",
      ))
    )
      return;
    await perform(async () => {
      await timesheetApi.saveWeek({
        items: Object.entries(e.timesheet_map).map(([day, ts]) => ({
          id: ts,
          ...payload(e, day, 0),
        })),
      });
      setMessage("已删除该行草稿");
    });
  };
  const handleSubmit = async () => {
    if (!checkClean()) return;
    const ids = entries
      .filter((e) => ["DRAFT", "REJECTED"].includes(e.status))
      .flatMap((e) => e.timesheet_ids);
    if (
      !ids.length ||
      !(await confirmAction("确认提交 " + ids.length + " 条工时审批？"))
    )
      return;
    await perform(async () => {
      const res = await timesheetApi.submit({ timesheet_ids: ids });
      const data = res.data?.data;
      if (data?.failed_count)
        setProblem(
          "部分提交失败，请检查 " +
            data.failed_count +
            " 条记录。" +
            (data.failed_items?.[0]?.error || ""),
        );
      else setMessage("工时已提交，请等待审批。");
    });
  };
  const handleCopyLastWeek = async () => {
    if (
      !checkClean() ||
      !(await confirmAction(
        "复制上周有明确归属的工时为本周草稿？请重新确认加班和工作内容。",
      ))
    )
      return;
    await perform(async () => {
      const resp = await timesheetApi.getWeek({
        week_start: formatFullDate(getWeekDates(weekOffset - 1)[0]),
      });
      const prev = (resp.data?.data || resp.data)?.timesheets || [];
      const items = [];
      for (const ts of prev) {
        if (!ts.project_id && !ts.rd_project_id && !indirect[ts.task_name])
          continue;
        const d = new Date(ts.work_date.slice(0, 10) + "T12:00:00");
        d.setDate(d.getDate() + 7);
        const day = formatFullDate(d);
        const other = indirect[ts.task_name] ? ts.task_name : null;
        if (
          entries.some(
            (e) =>
              e.hours[day] &&
              e.project_id === ts.project_id &&
              e.rd_project_id === ts.rd_project_id &&
              e.task_id === ts.task_id &&
              e.work_type === ts.work_type &&
              e.other_category === other,
          )
        )
          continue;
        items.push(
          payload(
            { ...ts, other_category: other, task_name: ts.description },
            day,
            Number(ts.work_hours),
          ),
        );
      }
      if (items.length) await timesheetApi.batchCreate({ timesheets: items });
      setMessage(
        "已复制 " + items.length + " 条。已有同类记录的日期请手动核对。",
      );
    });
  };
  return {
    entries,
    weekOffset,
    setWeekOffset: (v) => {
      if (!busy.current && checkClean()) setWeekOffset(v);
    },
    weekDates,
    isCurrentWeek: weekOffset === 0,
    loading,
    saving,
    projects,
    weeklyTotal,
    dailyTotals,
    problem,
    message,
    showAddDialog,
    setShowAddDialog: (v) => {
      if (!v || checkClean()) setShowAddDialog(v);
    },
    handleAddEntry,
    handleDeleteEntry,
    handleHoursChange,
    handleSaveDraft,
    handleSubmit,
    handleCopyLastWeek,
  };
}
