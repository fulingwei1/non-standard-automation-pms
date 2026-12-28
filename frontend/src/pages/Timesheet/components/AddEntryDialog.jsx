import { useState, useEffect } from "react";
import {
  Dialog,
  DialogContent,
  DialogHeader,
  DialogTitle,
  DialogFooter,
  DialogDescription,
} from "../../../components/ui/dialog";
import { Button } from "../../../components/ui/button";
import { Input } from "../../../components/ui/input";
import { DAY_NAMES } from "../constants";
import { formatDate, formatFullDate } from "../utils/dateUtils";
import { kinds, indirect } from "../hours";

const style =
  "w-full rounded-lg p-2.5 bg-slate-900 border border-slate-600 text-white";
export function AddEntryDialog({
  open,
  onOpenChange,
  onAdd,
  weekDates,
  projects,
  loading,
}) {
  const [mode, setMode] = useState("project"),
    [dest, choose] = useState(""),
    [task, selectTask] = useState("");
  const [kind, pick] = useState("NORMAL"),
    [note, explain] = useState(""),
    [hours, change] = useState({});
  const [ref, setRef] = useState(""),
    [machine, setMachine] = useState(""),
    [order, setOrder] = useState(""),
    [start, begin] = useState(""),
    [end, finish] = useState("");
  const [tasks, setTasks] = useState([]),
    [research, list] = useState([]),
    [error, fail] = useState("");
  useEffect(() => {
    if (!open) return;
    let live = true;
    if (mode === "research")
      import("../../../services/api/engineering")
        .then(({ rdProjectApi }) => rdProjectApi.list({ page_size: 100 }))
        .then((r) => {
          if (live) list(r.data?.items || r.data?.data?.items || []);
        })
        .catch(() => {
          if (live) fail("无法读取研发项目，请核实权限。");
        });
    if (mode === "project" && dest)
      import("../../../services/api")
        .then(({ progressApi }) =>
          progressApi.tasks.list({ project_id: Number(dest), page_size: 100 }),
        )
        .then((r) => {
          if (live) setTasks(r.data?.items || r.data?.data?.items || []);
        })
        .catch(() => {
          if (live) setTasks([]);
        });
    return () => {
      live = false;
    };
  }, [mode, dest, open]);
  const target = mode === "project" ? projects : research;
  const reset = () => {
    setRef("");
    setMachine("");
    setOrder("");
    begin("");
    finish("");
    choose("");
    selectTask("");
    pick("NORMAL");
    explain("");
    change({});
    fail("");
    setTasks([]);
  };
  const hasTime = Object.keys(hours).some((d) => Number(hours[d]) > 0);
  const valid =
    hasTime &&
    Object.values(hours).every(
      (v) => !v || (/^\d+(?:\.\d{1,2})?$/.test(v) && Number(v) <= 24),
    );
  async function submit() {
    if ((start || end) && (!start || !end || end <= start)) {
      fail("请完整填写同日开始和结束时间，跨日请拆分。");
      return;
    }
    if ([machine, order].some((x) => x && !/^[1-9]\d*$/.test(x))) {
      fail("机台和工单 ID 应为正整数。");
      return;
    }
    const ok = await onAdd({
      machine_id: machine ? Number(machine) : null,
      work_order_id: order ? Number(order) : null,
      reference: ref.trim(),
      start_at: start,
      end_at: end,
      project_id: mode === "project" ? Number(dest) : null,
      rd_project_id: mode === "research" ? Number(dest) : null,
      other_category: mode === "other" ? dest : null,
      work_type: kind,
      task_id: task ? Number(task) : null,
      task_name: note.trim(),
      hours,
    });
    if (ok) reset();
    else fail("保存未完成，请核对累计时长、工时类型和项目归属。");
  }
  return (
    <Dialog
      open={open}
      onOpenChange={(v) => {
        if (!loading) {
          if (!v) reset();
          onOpenChange(v);
        }
      }}
    >
      <DialogContent className="max-h-[90vh] overflow-y-auto sm:max-w-[680px]">
        <DialogHeader>
          <DialogTitle>添加工时记录</DialogTitle>
          <DialogDescription>
            同一任务的正常工时和加班分别登记。研发投入请注明试验或成果编号。
          </DialogDescription>
        </DialogHeader>
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
          <label>
            费用归属
            <select
              className={style}
              value={mode}
              onChange={(e) => {
                reset();
                setMode(e.target.value);
              }}
            >
              <option value="project">交付项目</option>
              <option value="research">研发项目</option>
              <option value="other">其他费用</option>
            </select>
          </label>
          <label>
            工时类型
            <select
              className={style}
              value={kind}
              disabled={dest === "LEAVE"}
              onChange={(e) => pick(e.target.value)}
            >
              {Object.entries(kinds)
                .filter(([k]) => k !== "LEAVE" || dest === "LEAVE")
                .map(([k, v]) => (
                  <option key={k} value={k}>
                    {v}
                  </option>
                ))}
            </select>
          </label>
          <label className="sm:col-span-2">
            {mode === "other"
              ? "费用类别"
              : mode === "research"
                ? "研发项目编号"
                : "交付项目编号"}
            <select
              className={style}
              value={dest}
              onChange={(e) => {
                choose(e.target.value);
                setMachine("");
                setOrder("");
                selectTask("");
                setTasks([]);
                if (e.target.value === "LEAVE") pick("LEAVE");
                else if (kind === "LEAVE") pick("NORMAL");
              }}
            >
              <option value="">请选择</option>
              {mode === "other"
                ? Object.entries(indirect).map(([k, v]) => (
                    <option key={k} value={k}>
                      {v}
                    </option>
                  ))
                : target.map((p) => (
                    <option key={p.id} value={p.id}>
                      {p.project_code || p.project_no || p.id} ·{" "}
                      {p.project_name}
                    </option>
                  ))}
            </select>
          </label>
          {mode === "project" && tasks.length > 0 && (
            <label className="sm:col-span-2">
              项目任务
              <select
                value={task}
                className={style}
                onChange={(e) => selectTask(e.target.value)}
              >
                <option value="">按下面的工作内容登记</option>
                {tasks.map((t) => (
                  <option key={t.id} value={t.id}>
                    {t.task_name}
                  </option>
                ))}
              </select>
            </label>
          )}
          <label className="sm:col-span-2">
            工作内容与依据
            <textarea
              className={style}
              value={note}
              maxLength={800}
              rows={2}
              onChange={(e) => explain(e.target.value)}
              placeholder="工单号、试验编号、调试记录或加班审批单号"
            />
          </label>
          <label className="sm:col-span-2">
            凭证或审批单号（选填）
            <Input
              value={ref}
              maxLength={100}
              onChange={(e) => setRef(e.target.value)}
            />
          </label>
          {mode === "project" && (
            <>
              <label>
                机台 ID（选填）
                <Input
                  inputMode="numeric"
                  value={machine}
                  onChange={(e) => setMachine(e.target.value)}
                  maxLength={10}
                />
              </label>
              <label>
                生产工单 ID（选填）
                <Input
                  inputMode="numeric"
                  value={order}
                  onChange={(e) => setOrder(e.target.value)}
                  maxLength={10}
                />
              </label>
            </>
          )}
          <label>
            开始时间（选填）
            <Input
              type="time"
              value={start}
              onChange={(e) => begin(e.target.value)}
            />
          </label>
          <label>
            结束时间（选填）
            <Input
              type="time"
              value={end}
              onChange={(e) => finish(e.target.value)}
            />
          </label>
          {(start || end) && (
            <small className="sm:col-span-2">
              起止时段适用于本行每个填报日。每天时长须匹配，休息间隔请拆开。
            </small>
          )}
        </div>
        <div className="grid grid-cols-3 gap-2 sm:grid-cols-7">
          {weekDates.map((date, i) => {
            const key = formatFullDate(date);
            return (
              <label key={key} className="text-xs">
                {DAY_NAMES[i]} {formatDate(date)}
                <Input
                  type="number"
                  min="0"
                  max="24"
                  step="0.01"
                  placeholder="小时"
                  aria-label={key + " 小时"}
                  value={hours[key] ?? ""}
                  onChange={(e) => change({ ...hours, [key]: e.target.value })}
                />
              </label>
            );
          })}
        </div>
        {error && (
          <p role="alert" className="text-amber-300">
            {error}
          </p>
        )}
        <DialogFooter>
          <Button
            variant="outline"
            disabled={loading}
            onClick={() => {
              reset();
              onOpenChange(false);
            }}
          >
            取消
          </Button>
          <Button
            onClick={submit}
            disabled={loading || !valid || !dest || note.trim().length < 2}
          >
            添加工时
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
