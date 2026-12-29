import { useEffect, useState } from "react";
import { projectLibrary as api } from "../../services/projectLibrary";

export const money = (value) =>
  value == null || value === ""
    ? "暂无"
    : "¥" +
      Number(value).toLocaleString("zh-CN", {
        minimumFractionDigits: 2,
        maximumFractionDigits: 4,
      });
export const sourceLabel = {
  purchase: "历史采购",
  standard: "标准成本",
  estimate: "工程估算",
  rfq: "供应商询价",
};
export const tierLabel = {
  basic: "基础档",
  standard: "标准档",
  premium: "高级档",
};

export function quantityOK(value, material = false) {
  const number = Number(value);
  return (
    number > 0 &&
    number < (material ? 1e6 : 1e8) &&
    /^\d*(?:\.\d{0,4}0*)?$/.test(String(value))
  );
}

export function explain(error) {
  const data = error?.response?.data;
  const detail = data?.detail || data?.message;
  if (typeof detail === "string") return detail;
  if (Array.isArray(detail)) {
    // 兼容系统 {field,message} 和 FastAPI {loc,msg,type,ctx} 两种格式。
    const names = {
      keyword: "检索词",
      quantity: "数量",
      unit_cost: "未税单位成本",
      name: "名称",
      unit: "单位",
      reason: "工程估算依据",
      request_id: "核价请求编号",
      key: "请求编号",
      tax_pct: "税率",
      margin_pct: "目标毛利率",
      lead_days: "交期",
      title: "工单标题",
      ticket_id: "工单编号",
    };
    const messages = detail
      .slice(0, 4)
      .map((item) => {
        if (typeof item === "string") return item;
        const loc = Array.isArray(item?.loc) ? item.loc : [];
        const field = loc.at(-1) || item?.field;
        const row = loc.indexOf("items");
        const line =
          row >= 0 && Number.isInteger(loc[row + 1])
            ? "第 " + (loc[row + 1] + 1) + " 行的"
            : "";
        const key =
          names[field] ||
          (!["query", "body", "path"].includes(field) && field ? field : "");
        const ctx = item?.ctx || {};
        const translated = {
          string_too_long:
            ctx.max_length != null && "不能超过 " + ctx.max_length + " 个字符",
          string_too_short:
            ctx.min_length != null && "至少需要 " + ctx.min_length + " 个字符",
          decimal_max_places:
            ctx.decimal_places != null &&
            "最多保留 " + ctx.decimal_places + " 位小数",
          decimal_max_digits:
            ctx.max_digits != null &&
            "总位数不能超过 " + ctx.max_digits + " 位",
          uuid_parsing: "不是有效的 UUID，请刷新后重试",
          uuid_type: "不是有效的 UUID，请刷新后重试",
          missing: "不能为空",
        }[item?.type];
        const cause = translated || item?.message || item?.msg;
        return cause ? (line + key + " " + cause).trim() : "";
      })
      .filter(Boolean);
    if (messages.length) return messages.join("。");
  }
  if (typeof data?.message === "string") return data.message;
  if (error?.code === "ECONNABORTED")
    return "等待超时，请先刷新流程记录再重试。";
  return error?.message || "读取失败，请稍后重试";
}

// 参数变化时隐藏旧结果，防止把迟到的响应展示在另一张单据下。
export function useRecords(method, params, refresh = 0, service = api) {
  const key = JSON.stringify(params);
  const [res, setRes] = useState({});
  useEffect(() => {
    if (key === "null") return;
    let current = true;
    service[method](JSON.parse(key)).then(
      (data) => current && setRes({ key, method, data, refresh }),
      (error) =>
        current && setRes({ key, method, error: explain(error), refresh }),
    );
    return () => {
      current = false;
    };
  }, [key, method, refresh, service]);
  if (key === "null") return {};
  return res.key === key && res.method === method && res.refresh === refresh
    ? res
    : { loading: true };
}

export function Feedback({ request }) {
  if (request.error)
    return (
      <p role="alert" className="pl-warning">
        {request.error}
      </p>
    );
  if (request.loading) return <p role="status">正在读取…</p>;
  if (request.data?.total === 0) return <p>没有符合条件的记录</p>;
  return null;
}

export function Pager({ data, onChange }) {
  if (!data?.pages || data.pages <= 1) return null;
  return (
    <div className="pl-row pl-between">
      <button disabled={data.page <= 1} onClick={() => onChange(data.page - 1)}>
        上一页
      </button>
      <span>
        {data.page} / {data.pages} 页
      </span>
      <button
        disabled={data.page >= data.pages}
        onClick={() => onChange(data.page + 1)}
      >
        下一页
      </button>
    </div>
  );
}
