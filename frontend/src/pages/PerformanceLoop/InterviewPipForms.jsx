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

function Field({ label, children }) {
  return (
    <div className="space-y-1">
      <Label className="text-xs text-slate-400">{label}</Label>
      {children}
    </div>
  );
}

export function InterviewCreateForm({ form, onChange, onSubmit }) {
  return (
    <Card hover={false}>
      <CardHeader>
        <CardTitle>新建面谈</CardTitle>
      </CardHeader>
      <CardContent className="grid gap-3 md:grid-cols-3">
        <Field label="员工 ID">
          <Input value={form.employee_id} onChange={(e) => onChange("employee_id", e.target.value)} />
        </Field>
        <Field label="周期">
          <Input value={form.period} onChange={(e) => onChange("period", e.target.value)} />
        </Field>
        <Field label="绩效等级">
          <Input
            value={form.performance_level}
            onChange={(e) => onChange("performance_level", e.target.value)}
          />
        </Field>
        <Field label="优势">
          <Textarea value={form.strengths} onChange={(e) => onChange("strengths", e.target.value)} />
        </Field>
        <Field label="不足">
          <Textarea value={form.weaknesses} onChange={(e) => onChange("weaknesses", e.target.value)} />
        </Field>
        <Field label="发展建议">
          <Textarea
            value={form.development_suggestions}
            onChange={(e) => onChange("development_suggestions", e.target.value)}
          />
        </Field>
        <div className="md:col-span-3">
          <Button onClick={onSubmit}>创建面谈</Button>
        </div>
      </CardContent>
    </Card>
  );
}

export function PipCreateForm({ form, onChange, onSubmit }) {
  return (
    <Card hover={false}>
      <CardHeader>
        <CardTitle>新建 PIP</CardTitle>
      </CardHeader>
      <CardContent className="grid gap-3 md:grid-cols-3">
        <Field label="员工 ID">
          <Input value={form.employee_id} onChange={(e) => onChange("employee_id", e.target.value)} />
        </Field>
        <Field label="关联面谈 ID">
          <Input value={form.interview_id} onChange={(e) => onChange("interview_id", e.target.value)} />
        </Field>
        <Field label="周期天数">
          <Select value={form.duration_days} onValueChange={(value) => onChange("duration_days", value)}>
            <SelectTrigger>
              <SelectValue />
            </SelectTrigger>
            <SelectContent>
              {["30", "60", "90"].map((item) => (
                <SelectItem key={item} value={item}>
                  {item} 天
                </SelectItem>
              ))}
            </SelectContent>
          </Select>
        </Field>
        <Field label="改进目标">
          <Textarea
            value={form.improvement_goals}
            onChange={(e) => onChange("improvement_goals", e.target.value)}
          />
        </Field>
        <Field label="成功标准">
          <Textarea
            value={form.success_criteria}
            onChange={(e) => onChange("success_criteria", e.target.value)}
          />
        </Field>
        <div className="flex items-end">
          <Button onClick={onSubmit}>创建 PIP</Button>
        </div>
      </CardContent>
    </Card>
  );
}
