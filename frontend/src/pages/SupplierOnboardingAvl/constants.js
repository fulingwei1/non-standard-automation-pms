export const REQUIRED_DOCS = [
  { doc_type: "BUSINESS_LICENSE", label: "Business License" },
  { doc_type: "ISO_SYSTEM", label: "ISO System" },
  { doc_type: "INDUSTRY_PERMIT", label: "Industry Permit" },
  { doc_type: "INVOICE_INFO", label: "Invoice Materials" },
];

export const APP_STATUS_LABEL = {
  DRAFT: "Draft",
  SUBMITTED: "Submitted",
  IN_SAMPLE: "Sample Review",
  PENDING_AVL: "Pending AVL",
  APPROVED: "Approved",
  REJECTED: "Rejected",
};

export const AVL_STATUS_LABEL = {
  PENDING: "Pending",
  APPROVED: "Approved",
  PROBATION: "Probation",
  SUSPENDED: "Suspended",
  BLACKLISTED: "Blacklisted",
  EXPIRED: "Expired",
};

export const TABS = [
  { key: "applications", label: "Onboarding Queue" },
  { key: "sample", label: "Sample Countersign" },
  { key: "avl", label: "AVL Register" },
];
