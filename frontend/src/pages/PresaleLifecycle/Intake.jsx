import { useState } from "react";
import { FileUp, ScanText, Copy } from "lucide-react";
import { Confirm, useFlowQuery, Files } from "./common";

export function PlanningNotice({ rights }) {
  if (!rights.intake || rights.plan) return null;
  return (
    <p className="pl-warn">
      当前账号可以登记询盘、确认需求，无法生成方案和核价。首次提取需求的账号将成为工单负责人。如需报价，请在提取前由具备相应权限的工单成员操作。
    </p>
  );
}

const roles = {
  agreement: "技术协议",
  drawing: "工程图纸",
  photo: "现场照片",
  supplement: "补充资料",
  inquiry: "原始询盘",
};
function fileSize(bytes) {
  if (bytes >= 1024 * 1024)
    return Number((bytes / 1024 / 1024).toFixed(2)) + " MB";
  if (bytes >= 1024) return Number((bytes / 1024).toFixed(1)) + " KB";
  return bytes + " B";
}

function defaultKind(name) {
  if (/图纸|图样|drawing|\.dxf$/i.test(name)) return "drawing";
  if (/\.(png|jpg|jpeg|webp|tiff?)$/i.test(name)) return "photo";
  return "agreement";
}

function Upload({ flow, send }) {
  const capabilities = useFlowQuery("capabilities", {});
  const limits = capabilities.data;
  const [inquiry, setInquiry] = useState(
    flow.data.inquiry || flow.prefill || "",
  );
  const [sources, setSources] = useState([]);
  const prior = (flow.data.sources || []).filter(
    (item) => item.name !== "客户询盘",
  );
  const [keep, setKeep] = useState(() => prior.map((s) => s.id));
  const keptSize = prior
    .filter((s) => keep.includes(s.id))
    .reduce((sum, s) => sum + s.size, 0);
  const newSize = sources.reduce((sum, s) => sum + s.file.size, 0);
  const [useAI, setAI] = useState(true);
  const [problem, setProblem] = useState("");
  const modelReady = limits?.ai_available;
  function addFiles(e) {
    if (!limits) {
      setProblem("资料读取组件尚未就绪，请稍后重新选择。");
      e.target.value = "";
      return;
    }
    const next = [...sources];
    let error = "";
    for (const file of Array.from(e.target.files)) {
      const ext = "." + file.name.split(".").at(-1).toLowerCase();
      if (!limits.formats.includes(ext))
        error = "不支持该格式，请先导出 PDF、DXF 或截图。";
      else if (!file.size || file.size > limits.max_file)
        error = "请上传非空且不超过 " + fileSize(limits.max_file) + " 的文件。";
      else if (
        keep.length + next.length >= limits.max_files ||
        next.reduce((n, x) => n + x.file.size, keptSize) + file.size >
          limits.max_total
      )
        error =
          "最多 " +
          limits.max_files +
          " 份资料，合计不超过 " +
          fileSize(limits.max_total) +
          "。";
      else if (
        next.some(
          (x) =>
            x.file.name === file.name &&
            x.file.size === file.size &&
            x.file.lastModified === file.lastModified,
        )
      )
        error = "同一份文件已在清单中。";
      else next.push({ file, kind: defaultKind(file.name) });
    }
    setSources(next);
    setProblem(error);
    e.target.value = "";
  }
  return (
    <>
      <h2>收集客户资料</h2>
      <p>可粘贴询盘、上传资料，或同时使用。提取结果只作为候选项。</p>
      <label>
        客户询盘
        <textarea
          rows={5}
          value={inquiry}
          maxLength={24000}
          placeholder="请粘贴客户原话，保留原始单位、验收条件和不确定项。"
          onChange={(e) => setInquiry(e.target.value)}
        />
      </label>
      {prior.length > 0 && (
        <div className="sl-note">
          <b>沿用本次资料</b>
          <p>
            取消勾选的附件仍保留在旧版本中。若客户更新了协议，请先取消旧版，再上传新版。
          </p>
          {prior.map((s) => (
            <Confirm
              key={s.id}
              label={roles[s.kind] + " " + s.name}
              checked={keep.includes(s.id)}
              onChange={(checked) =>
                setKeep(
                  checked ? [...keep, s.id] : keep.filter((id) => id !== s.id),
                )
              }
            />
          ))}
        </div>
      )}
      <label className="sl-upload">
        <FileUp size={23} />
        <span>添加技术协议、图纸或现场照片</span>
        <small>
          {limits
            ? limits.formats
                .map((ext) => ext.slice(1).toUpperCase())
                .join("、") +
              " · 最多 " +
              limits.max_files +
              " 份，每份 " +
              fileSize(limits.max_file) +
              "，合计 " +
              fileSize(limits.max_total) +
              (limits.max_pages ? "，PDF 最多 " + limits.max_pages + " 页" : "")
            : "正在读取支持的格式和限制…"}
        </small>
        <input
          aria-label="上传询盘资料"
          type="file"
          multiple
          disabled={!limits}
          onChange={addFiles}
          accept={limits?.formats.join(",")}
        />
      </label>
      {problem && (
        <p className="pl-warn" role="alert">
          {problem}
        </p>
      )}
      {sources.map((s, i) => (
        <div key={s.file.name + i} className="sl-upload-row">
          <span>
            {s.file.name}
            <small>{Math.ceil(s.file.size / 1024)} KB</small>
          </span>
          <select
            aria-label={"资料类别 " + (i + 1)}
            value={s.kind}
            onChange={(e) =>
              setSources(
                sources.map((x, n) =>
                  i === n ? { ...x, kind: e.target.value } : x,
                ),
              )
            }
          >
            {Object.entries(roles).map(([key, text]) => (
              <option key={key} value={key}>
                {text}
              </option>
            ))}
          </select>
          <button
            onClick={() => {
              setSources(sources.filter((_, n) => n !== i));
              setProblem("");
            }}
          >
            移除
          </button>
        </div>
      ))}
      {limits &&
        (keep.length + sources.length > limits.max_files ||
          keptSize + newSize > limits.max_total) && (
          <p role="alert" className="pl-warn">
            沿用和新上传的资料合计超过限制，请取消勾选旧版本或移除部分附件。
          </p>
        )}
      {capabilities.error && <p role="alert">{capabilities.error}</p>}
      {limits && (
        <>
          <Confirm
            label={
              modelReady
                ? "使用本机视觉模型 " + limits.model
                : "本机模型未就绪，使用本地规则" + (limits.ocr ? "和 OCR" : "")
            }
            checked={Boolean(modelReady && useAI)}
            disabled={!modelReady}
            onChange={setAI}
          />
          <small>
            原件保存在当前工单，模型分析仅访问服务端本机。照片推断需要人工复核。
          </small>
        </>
      )}
      {flow.status === "ANALYZED" && (
        <p className="pl-warn">
          重新分析会建立新版本。客户回复可追加在询盘中，尚未保存的确认值需重新核对。
        </p>
      )}
      <button
        className="pl-primary"
        disabled={
          !limits ||
          (!inquiry.trim() && !sources.length && !keep.length) ||
          keep.length + sources.length > limits.max_files ||
          keptSize + newSize > limits.max_total
        }
        onClick={() =>
          send("intake", {
            inquiry,
            sources,
            keep_source_ids: keep,
            use_local_ai: Boolean(useAI && modelReady),
          })
        }
      >
        <ScanText size={16} />
        提取技术需求
      </button>
    </>
  );
}

function Requirements({ flow, run }) {
  const a = flow.data.analysis;
  const [values, change] = useState(() =>
    Object.fromEntries(a.fields.map((f) => [f.key, f.value])),
  );
  const [note, setNote] = useState("");
  const [sync, setSync] = useState(false);
  const [copied, setCopied] = useState("");
  const unknown = new Set(flow.unknown_values || []);
  const missing = (key) => {
    const value = (values[key] || "")
      .normalize("NFKC")
      .replace(/\s+/g, "")
      .toLowerCase();
    return !value || unknown.has(value);
  };
  const unresolved = a.fields.filter(
    (f) => f.required && missing(f.key),
  ).length;
  const questions = a.questions.filter(
    (q) => q.key === "photo" || missing(q.key),
  );
  const text = questions.map((q, i) => i + 1 + ". " + q.question).join("\n");
  return (
    <>
      <div className="pl-row pl-between">
        <h2>核对工程需求</h2>
        <span className="sl-status">
          {a.engine === "local" ? "本机 AI + 原文校验" : "本地规则提取"}
        </span>
      </div>
      <Files flow={flow} />
      {a.warnings.map((w, i) => (
        <p key={i} className="pl-warn">
          {w}
        </p>
      ))}
      {a.discarded > 0 && (
        <small>有 {a.discarded} 条模型候选缺少有效依据，未采纳。</small>
      )}
      {a.observations.map((o, i) => (
        <div className="sl-note" key={i}>
          <b>
            画面观察 · {flow.data.sources[o.source]?.name} / {o.location}
          </b>
          <p>{o.observations.join("；")}</p>
          <small>仅供现场复核，不据此认定尺寸或安全性。</small>
        </div>
      ))}
      <div className="sl-note">
        <div className="pl-row pl-between">
          <h3>客户追问清单 · {questions.length}</h3>
          <button
            disabled={!text}
            onClick={async () => {
              try {
                await navigator.clipboard.writeText(text);
                setCopied("已复制，未对外发送");
              } catch {
                setCopied("请手动选中并复制下方清单");
              }
            }}
          >
            <Copy size={14} />
            复制问题
          </button>
        </div>
        {copied && <small>{copied}</small>}
        <p>{text || "已补全当前待追问项，请继续确认原始依据。"}</p>
      </div>
      <div className="sl-pairs">
        {a.fields.map((f) => (
          <div key={f.key} className="sl-field">
            <label>
              <span>
                {f.label}
                {f.required ? " *" : ""}{" "}
                {f.state === "conflict" && <em>存在冲突</em>}
              </span>
              <textarea
                rows={2}
                aria-label={f.label}
                maxLength={1200}
                value={values[f.key] || ""}
                onChange={(e) => change({ ...values, [f.key]: e.target.value })}
                placeholder={
                  f.required ? "填写客户确认值" : "可选，暂无依据可留空"
                }
              />
            </label>
            {!!f.candidates.length && (
              <details open={f.state === "conflict"}>
                <summary>{f.candidates.length} 条依据</summary>
                {f.candidates.map((c, i) => (
                  <div className="sl-cite" key={i}>
                    <small>
                      {flow.data.sources[c.source]?.name} · {c.location} ·{" "}
                      {c.method}
                      {c.ai_verified ? " / AI 同值" : ""}
                    </small>
                    <p>{c.evidence}</p>
                    <button
                      onClick={() => change({ ...values, [f.key]: c.value })}
                    >
                      采用 {c.value}
                    </button>
                  </div>
                ))}
              </details>
            )}
          </div>
        ))}
      </div>
      <label>
        客户确认依据与冲突处理说明
        <textarea
          rows={2}
          maxLength={1200}
          value={note}
          onChange={(e) => setNote(e.target.value)}
          placeholder="记录回复日期、协议版本及偏差处理结果。"
        />
      </label>
      {flow.ticket.opportunity_id && flow.permissions.backfill && (
        <Confirm
          checked={sync}
          onChange={setSync}
          label={
            "同时补齐商机 #" +
            flow.ticket.opportunity_id +
            " 的空白需求字段，保留人工值"
          }
        />
      )}
      <button
        className="pl-primary"
        disabled={unresolved > 0 || note.trim().length < 2}
        onClick={() =>
          run("confirm", {
            answers: values,
            confirmation: note,
            backfill: sync,
          })
        }
      >
        {unresolved
          ? "还有 " + unresolved + " 项需确认"
          : flow.permissions.matches
            ? "确认需求并检索项目"
            : "确认技术需求"}
      </button>
    </>
  );
}

export default function Intake({ flow, run }) {
  if (!flow.permissions.owner || !flow.permissions.intake)
    return (
      <>
        <Files flow={flow} />
        <p>由工单发起人准备资料并确认需求。</p>
      </>
    );
  if (flow.status === "NEW")
    return (
      <>
        <PlanningNotice rights={flow.permissions} />
        <Upload flow={flow} send={run} />
      </>
    );
  return (
    <>
      <Requirements flow={flow} run={run} />
      <details className="sl-fold">
        <summary>补交资料并重新分析</summary>
        <Upload flow={flow} send={run} />
      </details>
    </>
  );
}
