import {
  Button,
  Card,
  CardContent,
  CardHeader,
  CardTitle,
  Input,
  Label,
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
  Textarea,
} from "../../components/ui";

const GOAL_TYPES = ["KPI", "OKR", "CSF", "OBJECTIVE"];
const ALIGNMENT_TYPES = [
  { value: "PARENT", label: "父子承接" },
  { value: "LATERAL", label: "横向协同" },
];
const CONFIDENCE_STATUS = ["GREEN", "YELLOW", "RED"];

function Field({ label, children }) {
  return (
    <div className="space-y-1">
      <Label className="text-xs text-slate-400">{label}</Label>
      {children}
    </div>
  );
}

function TypeSelect({ value, onChange }) {
  return (
    <Select value={value} onValueChange={onChange}>
      <SelectTrigger>
        <SelectValue />
      </SelectTrigger>
      <SelectContent>
        {GOAL_TYPES.map((item) => (
          <SelectItem key={item} value={item}>
            {item}
          </SelectItem>
        ))}
      </SelectContent>
    </Select>
  );
}

export function AlignmentLinkForm({ form, onChange, onSubmit }) {
  return (
    <Card hover={false}>
      <CardHeader>
        <CardTitle>新建对齐关系</CardTitle>
      </CardHeader>
      <CardContent className="grid gap-3 md:grid-cols-3">
        <Field label="来源类型">
          <TypeSelect value={form.source_type} onChange={(value) => onChange("source_type", value)} />
        </Field>
        <Field label="来源 ID">
          <Input value={form.source_id} onChange={(e) => onChange("source_id", e.target.value)} />
        </Field>
        <Field label="对齐类型">
          <Select value={form.alignment_type} onValueChange={(value) => onChange("alignment_type", value)}>
            <SelectTrigger>
              <SelectValue />
            </SelectTrigger>
            <SelectContent>
              {ALIGNMENT_TYPES.map((item) => (
                <SelectItem key={item.value} value={item.value}>
                  {item.label}
                </SelectItem>
              ))}
            </SelectContent>
          </Select>
        </Field>
        <Field label="目标类型">
          <TypeSelect value={form.target_type} onChange={(value) => onChange("target_type", value)} />
        </Field>
        <Field label="目标 ID">
          <Input value={form.target_id} onChange={(e) => onChange("target_id", e.target.value)} />
        </Field>
        <Field label="备注">
          <Input value={form.note} onChange={(e) => onChange("note", e.target.value)} />
        </Field>
        <div className="md:col-span-3">
          <Button onClick={onSubmit}>创建对齐</Button>
        </div>
      </CardContent>
    </Card>
  );
}

export function ConfidenceForm({
  form,
  current,
  onChange,
  onLoad,
  onSubmit,
}) {
  return (
    <Card hover={false}>
      <CardHeader>
        <CardTitle>信心指数</CardTitle>
      </CardHeader>
      <CardContent className="grid gap-3 md:grid-cols-3">
        <Field label="目标类型">
          <TypeSelect value={form.goal_type} onChange={(value) => onChange("goal_type", value)} />
        </Field>
        <Field label="目标 ID">
          <Input value={form.goal_id} onChange={(e) => onChange("goal_id", e.target.value)} />
        </Field>
        <Field label="分数 (0-10)">
          <Input
            type="number"
            min="0"
            max="10"
            step="0.1"
            value={form.confidence_score}
            onChange={(e) => onChange("confidence_score", e.target.value)}
          />
        </Field>
        <Field label="状态">
          <Select
            value={form.confidence_status}
            onValueChange={(value) => onChange("confidence_status", value)}
          >
            <SelectTrigger>
              <SelectValue />
            </SelectTrigger>
            <SelectContent>
              {CONFIDENCE_STATUS.map((item) => (
                <SelectItem key={item} value={item}>
                  {item}
                </SelectItem>
              ))}
            </SelectContent>
          </Select>
        </Field>
        <Field label="说明">
          <Textarea value={form.comment} onChange={(e) => onChange("comment", e.target.value)} />
        </Field>
        <div className="flex items-end gap-2">
          <Button variant="outline" onClick={onLoad}>
            查询当前
          </Button>
          <Button onClick={onSubmit}>更新信心</Button>
        </div>
        {current ? (
          <p className="md:col-span-3 text-sm text-slate-300">
            当前：{current.confidence_score} / {current.confidence_status}
            {current.comment ? ` · ${current.comment}` : ""}
          </p>
        ) : null}
      </CardContent>
    </Card>
  );
}
