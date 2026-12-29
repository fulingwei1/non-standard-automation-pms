import { useEffect, useState } from "react";
import { PageHeader } from "../../components/layout";
import { usePermission } from "../../hooks/usePermission";
import { fatSatChecklistApi } from "../../services/api/fatSatChecklist";
import DefectPanel from "./DefectPanel";
import { TABS, errorText } from "./helpers";
import ReleasePanel from "./ReleasePanel";
import RunPanel from "./RunPanel";
import TemplatePanel from "./TemplatePanel";

export default function FatSatChecklist() {
  const { hasPermission, isLoading } = usePermission();
  const [tab, setTab] = useState("templates");
  const [groups, setGroups] = useState([]);
  const [templates, setTemplates] = useState([]);
  const [runs, setRuns] = useState([]);
  const [defects, setDefects] = useState([]);
  const [selectedRun, setSelectedRun] = useState(null);
  const [message, setMessage] = useState("");
  const [busy, setBusy] = useState(false);
  const [templateForm, setTemplateForm] = useState({
    template_code: "",
    template_name: "",
    checklist_type: "FAT",
    equipment_type: "",
    item_code: "",
    item_name: "",
    item_group: "SAFETY_INTERLOCK",
    is_blocker: true,
  });
  const [runForm, setRunForm] = useState({
    project_id: "",
    machine_id: "",
    template_id: "",
  });
  const [signForm, setSignForm] = useState({
    signature_note: "",
    customer_signer_name: "",
  });
  const [resultDrafts, setResultDrafts] = useState({});

  const canRead = hasPermission("fat_sat_checklist:read");
  const canManage = hasPermission("fat_sat_checklist:manage");
  const canCreate = hasPermission("fat_sat_checklist:create");
  const canUpdate = hasPermission("fat_sat_checklist:update");
  const canSign = hasPermission("fat_sat_checklist:sign");

  useEffect(() => {
    if (isLoading || !canRead) return;
    let cancelled = false;
    const load = async () => {
      try {
        const [groupRes, templateRes, runRes, defectRes] = await Promise.all([
          fatSatChecklistApi.listGroups(),
          fatSatChecklistApi.listTemplates({ page_size: 50 }),
          fatSatChecklistApi.listRuns({ page_size: 50 }),
          fatSatChecklistApi.listDefects({ only_open: true, page_size: 50 }),
        ]);
        if (cancelled) return;
        setGroups(groupRes.data?.data || groupRes.data || []);
        setTemplates(templateRes.data?.data?.items || []);
        setRuns(runRes.data?.data?.items || []);
        setDefects(defectRes.data?.data?.items || []);
      } catch (error) {
        if (!cancelled) setMessage(errorText(error));
      }
    };
    load();
    return () => {
      cancelled = true;
    };
  }, [isLoading, canRead]);

  const refreshRun = async (runId) => {
    const res = await fatSatChecklistApi.getRun(runId);
    const run = res.data?.data || res.data;
    setSelectedRun(run);
    setRuns((prev) => prev.map((item) => (item.id === run.id ? run : item)));
  };

  const refreshDefects = async () => {
    const defectRes = await fatSatChecklistApi.listDefects({
      only_open: true,
      page_size: 50,
    });
    setDefects(defectRes.data?.data?.items || []);
  };

  const handleCreateTemplate = async (event) => {
    event.preventDefault();
    if (!canManage) return;
    setBusy(true);
    setMessage("");
    try {
      await fatSatChecklistApi.createTemplate({
        template_code: templateForm.template_code.trim(),
        template_name: templateForm.template_name.trim(),
        checklist_type: templateForm.checklist_type,
        equipment_type: templateForm.equipment_type.trim(),
        items: [
          {
            item_code: templateForm.item_code.trim(),
            item_name: templateForm.item_name.trim(),
            item_group: templateForm.item_group,
            is_blocker: Boolean(templateForm.is_blocker),
            sort_order: 1,
          },
        ],
      });
      const templateRes = await fatSatChecklistApi.listTemplates({ page_size: 50 });
      setTemplates(templateRes.data?.data?.items || []);
      setMessage("模板已创建");
    } catch (error) {
      setMessage(errorText(error));
    } finally {
      setBusy(false);
    }
  };

  const handleCreateRun = async (event) => {
    event.preventDefault();
    if (!canCreate) return;
    setBusy(true);
    setMessage("");
    try {
      const payload = {
        project_id: Number(runForm.project_id),
        template_id: Number(runForm.template_id),
      };
      if (runForm.machine_id) payload.machine_id = Number(runForm.machine_id);
      const res = await fatSatChecklistApi.createRun(payload);
      const run = res.data?.data || res.data;
      setRuns((prev) => [run, ...prev]);
      setSelectedRun(run);
      setTab("runs");
      setMessage("执行单已实例化");
    } catch (error) {
      setMessage(errorText(error));
    } finally {
      setBusy(false);
    }
  };

  const handleSaveResult = async (result) => {
    if (!canUpdate || !selectedRun) return;
    const draft = resultDrafts[result.id] || {};
    setBusy(true);
    setMessage("");
    try {
      await fatSatChecklistApi.updateResult(result.id, {
        result_status: draft.result_status || "PASS",
        actual_value: draft.actual_value || "",
        photo_urls: draft.photo_urls || "",
        remark: draft.remark || "",
      });
      await refreshRun(selectedRun.id);
      await refreshDefects();
      setMessage("实测结果已保存");
    } catch (error) {
      setMessage(errorText(error));
    } finally {
      setBusy(false);
    }
  };

  const handleCloseDefect = async (defectId) => {
    if (!canUpdate) return;
    setBusy(true);
    setMessage("");
    try {
      await fatSatChecklistApi.closeDefect(defectId, {
        recheck_conclusion: "复检通过，缺陷已闭环",
        result_status: "PASS",
      });
      await refreshDefects();
      if (selectedRun) await refreshRun(selectedRun.id);
      setMessage("缺陷已闭环");
    } catch (error) {
      setMessage(errorText(error));
    } finally {
      setBusy(false);
    }
  };

  const handleSignInternal = async () => {
    if (!canSign || !selectedRun) return;
    setBusy(true);
    setMessage("");
    try {
      await fatSatChecklistApi.signInternal(selectedRun.id, {
        signature_note: signForm.signature_note || "内部质检确认",
      });
      await refreshRun(selectedRun.id);
      setMessage("内部签字完成");
    } catch (error) {
      setMessage(errorText(error));
    } finally {
      setBusy(false);
    }
  };

  const handleSignCustomer = async () => {
    if (!canSign || !selectedRun) return;
    setBusy(true);
    setMessage("");
    try {
      await fatSatChecklistApi.signCustomer(selectedRun.id, {
        customer_signer_name: signForm.customer_signer_name || "客户代表",
        signature_note: signForm.signature_note || "客户确认放行",
      });
      await refreshRun(selectedRun.id);
      setMessage("客户签字完成，已放行");
    } catch (error) {
      setMessage(errorText(error));
    } finally {
      setBusy(false);
    }
  };

  if (isLoading) {
    return <p className="p-4 text-sm text-slate-600">正在核对权限…</p>;
  }
  if (!canRead) {
    return (
      <p className="p-4 text-sm text-slate-600">
        当前账号无 FAT/SAT 点检查看权限。
      </p>
    );
  }

  return (
    <div className="space-y-4 p-4 max-w-6xl mx-auto">
      <PageHeader
        title="FAT/SAT 调试点检中心"
        description="标准化出厂 FAT / 现场 SAT 点检、缺陷闭环与双签放行"
      />

      <div className="flex flex-wrap gap-2">
        {TABS.map((item) => (
          <button
            key={item.key}
            type="button"
            className={`px-3 py-1.5 text-sm rounded border ${
              tab === item.key
                ? "bg-slate-800 text-white border-slate-800"
                : "bg-white text-slate-700 border-slate-200"
            }`}
            onClick={() => setTab(item.key)}
          >
            {item.label}
          </button>
        ))}
      </div>

      {message ? (
        <div className="rounded border border-slate-200 bg-slate-50 px-3 py-2 text-sm">
          {message}
        </div>
      ) : null}

      {tab === "templates" ? (
        <TemplatePanel
          canManage={canManage}
          busy={busy}
          groups={groups}
          templates={templates}
          templateForm={templateForm}
          setTemplateForm={setTemplateForm}
          onCreateTemplate={handleCreateTemplate}
        />
      ) : null}

      {tab === "runs" ? (
        <RunPanel
          canCreate={canCreate}
          canUpdate={canUpdate}
          busy={busy}
          runs={runs}
          templates={templates}
          selectedRun={selectedRun}
          runForm={runForm}
          setRunForm={setRunForm}
          resultDrafts={resultDrafts}
          setResultDrafts={setResultDrafts}
          onCreateRun={handleCreateRun}
          onSelectRun={refreshRun}
          onSaveResult={handleSaveResult}
        />
      ) : null}

      {tab === "defects" ? (
        <DefectPanel
          canUpdate={canUpdate}
          busy={busy}
          defects={defects}
          onCloseDefect={handleCloseDefect}
        />
      ) : null}

      {tab === "release" ? (
        <ReleasePanel
          canSign={canSign}
          busy={busy}
          runs={runs}
          selectedRun={selectedRun}
          signForm={signForm}
          setSignForm={setSignForm}
          onSelectRun={refreshRun}
          onSignInternal={handleSignInternal}
          onSignCustomer={handleSignCustomer}
        />
      ) : null}
    </div>
  );
}
