import { Fragment } from "react";
import {
  Alert,
  AlertDescription,
  Badge,
  Button,
  Card,
  CardContent,
  CardHeader,
  CardTitle,
  Checkbox,
  FormSelect,
  FormTextarea,
  Label,
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
  toast,
} from "../../components/ui";
import { BATCH_STATUS, errText, readUpload } from "./helpers";

export function SummaryCards({ summary }) {
  const items = [
    { label: "已配置 ERP 连接器", value: summary?.connector_count ?? 0 },
    { label: "近 30 天清洗批次", value: summary?.batch_count_30d ?? 0 },
    { label: "通过率", value: `${summary?.pass_rate_pct ?? 0}%` },
    { label: "待处理脏数据", value: summary?.pending_error_count ?? 0 },
  ];
  return (
    <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
      {items.map((item) => (
        <Card key={item.label} hover={false}>
          <CardContent className="p-3 pt-3">
            <div className="text-[13px] text-muted-foreground">{item.label}</div>
            <div className="mt-1.5 text-2xl font-semibold tabular-nums text-foreground">
              {item.value}
            </div>
          </CardContent>
        </Card>
      ))}
    </div>
  );
}

export function Section({ title, actions, children }) {
  return (
    <Card hover={false}>
      <CardHeader className="flex flex-row flex-wrap items-center justify-between gap-2 space-y-0">
        <CardTitle className="text-base">{title}</CardTitle>
        {actions && <div className="flex flex-wrap gap-2">{actions}</div>}
      </CardHeader>
      <CardContent className="space-y-4">{children}</CardContent>
    </Card>
  );
}

export function Notice({ variant = "destructive", children }) {
  if (!children) return null;
  return (
    <Alert variant={variant}>
      <AlertDescription>{children}</AlertDescription>
    </Alert>
  );
}

export function StatusBadge({ status }) {
  const meta = BATCH_STATUS[status] || { label: status, variant: "secondary" };
  return <Badge variant={meta.variant} className="whitespace-nowrap">{meta.label}</Badge>;
}

export function DataTable({ columns, rows, empty, loading, rowKey, renderExpanded }) {
  if (!rows?.length) {
    return (
      <p className="py-6 text-center text-sm text-muted-foreground">
        {loading ? "加载中…" : empty || "暂无数据"}
      </p>
    );
  }
  return (
    <Table>
      <TableHeader>
        <TableRow>
          {columns.map((c) => (
            <TableHead key={c.key} className="whitespace-nowrap px-3">{c.label}</TableHead>
          ))}
        </TableRow>
      </TableHeader>
      <TableBody>
        {rows.map((row) => {
          const expanded = renderExpanded?.(row);
          return (
            <Fragment key={rowKey ? rowKey(row) : row.id}>
              <TableRow>
                {columns.map((c) => (
                  <TableCell key={c.key} className="whitespace-nowrap px-3 text-foreground">
                    {c.render ? c.render(row) : row[c.key] ?? "-"}
                  </TableCell>
                ))}
              </TableRow>
              {expanded && (
                <TableRow>
                  <TableCell colSpan={columns.length}>{expanded}</TableCell>
                </TableRow>
              )}
            </Fragment>
          );
        })}
      </TableBody>
    </Table>
  );
}

export function Pager({ page, total = 0, pages = 0, onChange }) {
  if (!total) return null;
  return (
    <div className="flex items-center justify-end gap-3 text-sm text-muted-foreground">
      <span>共 {total} 条，第 {page}/{Math.max(pages, 1)} 页</span>
      <Button size="sm" variant="outline" disabled={page <= 1} onClick={() => onChange(page - 1)}>
        上一页
      </Button>
      <Button size="sm" variant="outline" disabled={page >= pages} onClick={() => onChange(page + 1)}>
        下一页
      </Button>
    </div>
  );
}

export function OptionSelect({ options, allLabel, ...props }) {
  return (
    <FormSelect {...props}>
      {allLabel && <option value="">{allLabel}</option>}
      {Object.entries(options).map(([value, label]) => (
        <option key={value} value={value}>{label}</option>
      ))}
    </FormSelect>
  );
}

export function CheckField({ id, label, checked, onChange }) {
  return (
    <div className="flex items-center gap-2">
      <Checkbox id={id} checked={checked} onCheckedChange={(v) => onChange(v === true)} />
      <Label htmlFor={id}>{label}</Label>
    </div>
  );
}

export function SourceInput({ id, label, placeholder, value, onChange }) {
  const handleFile = async (e) => {
    const file = e.target.files?.[0];
    e.target.value = "";
    if (!file) return;
    try {
      onChange({ text: "", file: await readUpload(file) });
    } catch (err) {
      toast.error(errText(err));
    }
  };
  return (
    <div className="space-y-2">
      {value.file ? (
        <div className="flex items-center gap-3 text-sm text-foreground">
          <span>已选择文件：{value.file.name}</span>
          <Button size="sm" variant="ghost" onClick={() => onChange({ text: "", file: null })}>
            移除文件
          </Button>
        </div>
      ) : (
        <FormTextarea
          name={id}
          label={label}
          rows={7}
          placeholder={placeholder}
          value={value.text}
          onChange={(e) => onChange({ text: e.target.value, file: null })}
        />
      )}
      <label className="inline-flex cursor-pointer items-center gap-2 rounded-md border border-border px-3 py-1.5 text-sm text-foreground hover:bg-surface-200 focus-within:ring-2 focus-within:ring-primary">
        上传文件（CSV / Excel / JSON）
        <input
          type="file"
          className="sr-only"
          aria-label={`${label}文件`}
          accept=".csv,.txt,.json,.xlsx,.xls"
          onChange={handleFile}
        />
      </label>
    </div>
  );
}
