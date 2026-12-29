import { useCallback, useEffect, useState } from "react";
import { supplierOnboardingApi } from "../../../services/api/supplierOnboarding";
import { toast } from "../../../components/ui/toast";
import { REQUIRED_DOCS } from "../constants";

const emptyForm = () => ({
  company_name: "",
  uscc: "",
  bank_name: "",
  bank_account: "",
  main_category: "",
  related_party_declared: true,
  related_party_note: "",
  vendor_id: "",
  qualifications: REQUIRED_DOCS.map((d) => ({
    doc_type: d.doc_type,
    doc_name: d.label,
    file_url: "",
    expiry_date: "",
  })),
});

export function useSupplierOnboardingAvl() {
  const [tab, setTab] = useState("applications");
  const [loading, setLoading] = useState(false);
  const [applications, setApplications] = useState([]);
  const [reviews, setReviews] = useState([]);
  const [avlEntries, setAvlEntries] = useState([]);
  const [form, setForm] = useState(emptyForm);
  const [sampleForm, setSampleForm] = useState({
    application_id: "",
    sample_batch_no: "",
  });

  const loadAll = useCallback(async () => {
    setLoading(true);
    try {
      const [apps, samples, avl] = await Promise.all([
        supplierOnboardingApi.listApplications({ page: 1, page_size: 50 }),
        supplierOnboardingApi.listSampleReviews({ page: 1, page_size: 50 }),
        supplierOnboardingApi.listAvl({ page: 1, page_size: 50 }),
      ]);
      setApplications(apps?.data?.items || apps?.items || []);
      setReviews(samples?.data?.items || samples?.items || []);
      setAvlEntries(avl?.data?.items || avl?.items || []);
    } catch (err) {
      console.error(err);
      toast.error("Failed to load supplier onboarding data");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadAll();
  }, [loadAll]);

  const createApplication = async () => {
    try {
      const payload = {
        ...form,
        vendor_id: form.vendor_id ? Number(form.vendor_id) : null,
        qualifications: form.qualifications.map((q) => ({
          ...q,
          expiry_date: q.expiry_date || null,
          file_url: q.file_url || null,
        })),
      };
      await supplierOnboardingApi.createApplication(payload);
      toast.success("Application created");
      setForm(emptyForm());
      await loadAll();
    } catch (err) {
      toast.error(err?.response?.data?.detail?.message || "Create failed");
    }
  };

  const submitApplication = async (id) => {
    try {
      await supplierOnboardingApi.submitApplication(id);
      toast.success("Submitted for final review");
      await loadAll();
    } catch (err) {
      toast.error(err?.response?.data?.detail?.message || "Submit blocked");
    }
  };

  const createSampleReview = async () => {
    try {
      await supplierOnboardingApi.createSampleReview({
        application_id: Number(sampleForm.application_id),
        sample_batch_no: sampleForm.sample_batch_no,
      });
      toast.success("Sample review created");
      setSampleForm({ application_id: "", sample_batch_no: "" });
      await loadAll();
    } catch (err) {
      toast.error(err?.response?.data?.detail?.message || "Create review failed");
    }
  };

  const recordOpinion = async (reviewId, party, result) => {
    try {
      await supplierOnboardingApi.recordOpinion(reviewId, {
        party,
        result,
        comment: `${party} ${result}`,
      });
      toast.success("Opinion recorded");
      await loadAll();
    } catch (err) {
      toast.error(err?.response?.data?.detail?.message || "Opinion failed");
    }
  };

  const approveAvl = async (applicationId, sampleReviewId, vendorId) => {
    try {
      await supplierOnboardingApi.approveAvl({
        application_id: applicationId,
        sample_review_id: sampleReviewId,
        vendor_id: vendorId || null,
        status: "APPROVED",
      });
      toast.success("Approved into AVL");
      await loadAll();
    } catch (err) {
      toast.error(err?.response?.data?.detail?.message || "AVL approve failed");
    }
  };

  const updateAvlStatus = async (avlId, status) => {
    try {
      await supplierOnboardingApi.updateAvlStatus(avlId, {
        status,
        reason: `Workbench set ${status}`,
      });
      toast.success(`AVL status -> ${status}`);
      await loadAll();
    } catch (err) {
      toast.error(err?.response?.data?.detail?.message || "Status update failed");
    }
  };

  return {
    tab,
    setTab,
    loading,
    applications,
    reviews,
    avlEntries,
    form,
    setForm,
    sampleForm,
    setSampleForm,
    createApplication,
    submitApplication,
    createSampleReview,
    recordOpinion,
    approveAvl,
    updateAvlStatus,
    reload: loadAll,
  };
}
