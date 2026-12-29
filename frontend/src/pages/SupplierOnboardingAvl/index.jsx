/**
 * Supplier Onboarding & AVL Workbench
 * Queue, qualification check, sample countersign, AVL status / blacklist.
 */
import { PageHeader } from "../../components/layout";
import { Button, Card, CardContent, CardHeader, CardTitle, Input } from "../../components/ui";
import { cn } from "../../lib/utils";
import { APP_STATUS_LABEL, AVL_STATUS_LABEL, REQUIRED_DOCS, TABS } from "./constants";
import { useSupplierOnboardingAvl } from "./hooks/useSupplierOnboardingAvl";

function QualInputs({ form, setForm }) {
  return (
    <div className="space-y-2">
      {REQUIRED_DOCS.map((doc, idx) => (
        <div key={doc.doc_type} className="grid gap-2 md:grid-cols-3">
          <div className="text-sm self-center">{doc.label}</div>
          <Input
            placeholder="File URL"
            value={form.qualifications[idx].file_url}
            onChange={(e) => {
              const next = [...form.qualifications];
              next[idx] = { ...next[idx], file_url: e.target.value };
              setForm({ ...form, qualifications: next });
            }}
          />
          <Input
            type="date"
            value={form.qualifications[idx].expiry_date}
            onChange={(e) => {
              const next = [...form.qualifications];
              next[idx] = { ...next[idx], expiry_date: e.target.value };
              setForm({ ...form, qualifications: next });
            }}
          />
        </div>
      ))}
    </div>
  );
}

function ApplicationTab({ state }) {
  const { form, setForm, applications, createApplication, submitApplication, loading } = state;
  return (
    <div className="grid gap-6 lg:grid-cols-2">
      <Card>
        <CardHeader>
          <CardTitle>New Onboarding Application</CardTitle>
        </CardHeader>
        <CardContent className="space-y-3">
          <Input
            placeholder="Company name"
            value={form.company_name}
            onChange={(e) => setForm({ ...form, company_name: e.target.value })}
          />
          <Input
            placeholder="USCC"
            value={form.uscc}
            onChange={(e) => setForm({ ...form, uscc: e.target.value })}
          />
          <Input
            placeholder="Main category"
            value={form.main_category}
            onChange={(e) => setForm({ ...form, main_category: e.target.value })}
          />
          <Input
            placeholder="Bank name"
            value={form.bank_name}
            onChange={(e) => setForm({ ...form, bank_name: e.target.value })}
          />
          <Input
            placeholder="Bank account"
            value={form.bank_account}
            onChange={(e) => setForm({ ...form, bank_account: e.target.value })}
          />
          <Input
            placeholder="Vendor ID (optional)"
            value={form.vendor_id}
            onChange={(e) => setForm({ ...form, vendor_id: e.target.value })}
          />
          <QualInputs form={form} setForm={setForm} />
          <Button onClick={createApplication} disabled={loading}>
            Create Draft
          </Button>
        </CardContent>
      </Card>
      <Card>
        <CardHeader>
          <CardTitle>Application Queue</CardTitle>
        </CardHeader>
        <CardContent className="space-y-3">
          {applications.length === 0 && (
            <p className="text-sm text-muted-foreground">No applications yet.</p>
          )}
          {applications.map((app) => (
            <div
              key={app.id}
              className="flex items-center justify-between border-b border-border/60 py-2"
            >
              <div>
                <div className="font-medium">{app.company_name}</div>
                <div className="text-xs text-muted-foreground">
                  {app.application_no} · {APP_STATUS_LABEL[app.status] || app.status}
                </div>
              </div>
              {["DRAFT", "REJECTED"].includes(app.status) && (
                <Button size="sm" variant="outline" onClick={() => submitApplication(app.id)}>
                  Submit
                </Button>
              )}
            </div>
          ))}
        </CardContent>
      </Card>
    </div>
  );
}

function SampleTab({ state }) {
  const {
    sampleForm,
    setSampleForm,
    reviews,
    applications,
    createSampleReview,
    recordOpinion,
    approveAvl,
  } = state;
  return (
    <div className="space-y-6">
      <Card>
        <CardHeader>
          <CardTitle>Start Sample Review</CardTitle>
        </CardHeader>
        <CardContent className="flex flex-wrap gap-2">
          <Input
            placeholder="Application ID"
            value={sampleForm.application_id}
            onChange={(e) =>
              setSampleForm({ ...sampleForm, application_id: e.target.value })
            }
          />
          <Input
            placeholder="Sample batch no"
            value={sampleForm.sample_batch_no}
            onChange={(e) =>
              setSampleForm({ ...sampleForm, sample_batch_no: e.target.value })
            }
          />
          <Button onClick={createSampleReview}>Create</Button>
        </CardContent>
      </Card>
      <Card>
        <CardHeader>
          <CardTitle>Three-party Countersign</CardTitle>
        </CardHeader>
        <CardContent className="space-y-4">
          {reviews.map((review) => {
            const app = applications.find((a) => a.id === review.application_id);
            return (
              <div key={review.id} className="rounded-md border border-border/70 p-3 space-y-2">
                <div className="text-sm font-medium">
                  #{review.id} {review.sample_batch_no} · {review.status}
                </div>
                <div className="flex flex-wrap gap-2">
                  {["quality", "engineering", "procurement"].map((party) => (
                    <Button
                      key={party}
                      size="sm"
                      variant="outline"
                      onClick={() => recordOpinion(review.id, party, "PASS")}
                    >
                      {party} PASS
                    </Button>
                  ))}
                  <Button
                    size="sm"
                    variant="destructive"
                    onClick={() => recordOpinion(review.id, "quality", "REJECT")}
                  >
                    Quality REJECT
                  </Button>
                  {review.status === "PASSED" && (
                    <Button
                      size="sm"
                      onClick={() =>
                        approveAvl(review.application_id, review.id, app?.vendor_id)
                      }
                    >
                      Approve to AVL
                    </Button>
                  )}
                </div>
              </div>
            );
          })}
        </CardContent>
      </Card>
    </div>
  );
}

function AvlTab({ state }) {
  const { avlEntries, updateAvlStatus } = state;
  return (
    <Card>
      <CardHeader>
        <CardTitle>Approved Vendor List</CardTitle>
      </CardHeader>
      <CardContent className="space-y-3">
        {avlEntries.map((entry) => (
          <div
            key={entry.id}
            className="flex flex-wrap items-center justify-between gap-2 border-b border-border/60 py-2"
          >
            <div>
              <div className="font-medium">{entry.avl_no}</div>
              <div className="text-xs text-muted-foreground">
                Vendor #{entry.vendor_id} · {AVL_STATUS_LABEL[entry.status] || entry.status}
                {entry.next_review_date ? ` · next review ${entry.next_review_date}` : ""}
              </div>
            </div>
            <div className="flex gap-2">
              <Button size="sm" variant="outline" onClick={() => updateAvlStatus(entry.id, "SUSPENDED")}>
                Freeze
              </Button>
              <Button
                size="sm"
                variant="destructive"
                onClick={() => updateAvlStatus(entry.id, "BLACKLISTED")}
              >
                Blacklist
              </Button>
              <Button size="sm" onClick={() => updateAvlStatus(entry.id, "APPROVED")}>
                Restore
              </Button>
            </div>
          </div>
        ))}
        {avlEntries.length === 0 && (
          <p className="text-sm text-muted-foreground">AVL is empty.</p>
        )}
      </CardContent>
    </Card>
  );
}

export default function SupplierOnboardingAvl() {
  const state = useSupplierOnboardingAvl();
  return (
    <div className="space-y-6">
      <PageHeader
        title="Supplier Onboarding & AVL"
        description="Qualification gate, sample countersign, AVL register and PO hard-block controls."
      />
      <div className="flex gap-2">
        {TABS.map((item) => (
          <Button
            key={item.key}
            variant={state.tab === item.key ? "default" : "outline"}
            className={cn(state.tab === item.key && "shadow-sm")}
            onClick={() => state.setTab(item.key)}
          >
            {item.label}
          </Button>
        ))}
      </div>
      {state.tab === "applications" && <ApplicationTab state={state} />}
      {state.tab === "sample" && <SampleTab state={state} />}
      {state.tab === "avl" && <AvlTab state={state} />}
    </div>
  );
}
