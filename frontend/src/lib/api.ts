export interface CurrencyTotals {
  currency: string;
  outstanding_total: string;
  outstanding_count: number;
  overdue_total: string;
  overdue_count: number;
}

export interface InvoiceSummary {
  id: number;
  invoice_number: string;
  client: string;
  amount: string;
  paid_amount: string;
  balance_remaining: string;
  currency: string;
  issue_date?: string;
  due_date: string;
  status: "unpaid" | "partly_paid" | "paid" | "overdue" | "review";
  is_overdue: boolean;
  days_overdue: number;
}

export interface OverviewResponse {
  totals_by_currency: CurrencyTotals[];
  pending_review_count: number;
  needs_attention: InvoiceSummary[];
  last_sync: {
    id: number;
    status: string;
    finished_at: string;
    summary_text: string;
  } | null;
}

export interface PaymentRecord {
  id: number;
  amount: string;
  currency: string;
  payment_date: string;
  payment_reference: string | null;
  status: string;
  is_duplicate: boolean;
  trusted_sender: boolean;
}

export interface SourceDocRecord {
  id: number;
  source_type: string;
  filename: string;
  sender: string | null;
  subject: string | null;
  doc_type: string;
  trusted_sender: boolean;
  raw_text: string;
}

export interface ReminderDraftRecord {
  id: number;
  recipient_email: string;
  subject: string;
  body: string;
  status: "draft" | "edited" | "approved";
  updated_at: string;
  approved_at: string | null;
}

export interface InvoiceDetail extends InvoiceSummary {
  issue_date: string;
  payments: PaymentRecord[];
  source_documents: SourceDocRecord[];
  draft_eligibility: {
    eligible: boolean;
    reason: string | null;
    client_email: string | null;
  };
  reminder_draft: ReminderDraftRecord | null;
}

export interface ReviewItemRecord {
  id: number;
  reason_code: string;
  reason: string;
  is_untrusted_sender: boolean;
  decision: "pending" | "confirmed" | "rejected";
  evidence: {
    client: string | null;
    invoice_number: string | null;
    amount: string;
    currency: string;
    payment_date: string;
    payment_reference: string | null;
    sender: string | null;
    subject: string | null;
  };
  email: {
    id: number;
    sender: string | null;
    subject: string | null;
    filename: string;
    raw_text: string;
    trusted_sender: boolean;
  };
  candidate_invoice: InvoiceSummary | null;
}

export interface ReviewQueueResponse {
  pending_count: number;
  items: ReviewItemRecord[];
}

const API_BASE =
  process.env.NEXT_PUBLIC_API_URL?.replace(/\/$/, "") || "http://localhost:8000";

async function requestJson<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`${API_BASE}${path}`, {
    ...init,
    cache: "no-store",
    headers: {
      "Content-Type": "application/json",
      ...(init?.headers || {}),
    },
  });
  if (!res.ok) {
    const text = await res.text();
    throw new Error(text || `Request failed with status ${res.status}`);
  }
  return (await res.json()) as T;
}

export function fetchOverview(): Promise<OverviewResponse> {
  return requestJson<OverviewResponse>("/api/overview");
}

export function fetchInvoices(status = "all", q = ""): Promise<{
  invoices: InvoiceSummary[];
  total: number;
}> {
  const params = new URLSearchParams();
  if (status) params.set("status", status);
  if (q.trim()) params.set("q", q.trim());
  return requestJson(`/api/invoices?${params.toString()}`);
}

export function fetchInvoiceDetail(id: string | number): Promise<InvoiceDetail> {
  return requestJson<InvoiceDetail>(`/api/invoices/${id}`);
}

export function fetchReviewQueue(): Promise<ReviewQueueResponse> {
  return requestJson<ReviewQueueResponse>("/api/review");
}

export function postReviewDecision(
  reviewId: number,
  decision: "confirmed" | "rejected"
): Promise<{ item: ReviewItemRecord; pending_count: number }> {
  return requestJson(`/api/review/${reviewId}/decision`, {
    method: "POST",
    body: JSON.stringify({ decision }),
  });
}

export interface AskCitation {
  source_type: "invoice" | "email";
  id: number;
  label: string;
  href: string | null;
  snippet: string;
}

export interface AskResponse {
  answer: string;
  route: "sql_query" | "email_search" | "no_evidence" | "out_of_scope";
  query_name: string | null;
  citations: AskCitation[];
}

export function postAsk(question: string): Promise<AskResponse> {
  return requestJson<AskResponse>("/api/ask", {
    method: "POST",
    body: JSON.stringify({ question }),
  });
}

export function triggerSync(): Promise<{
  id: number;
  status: string;
  documents_ingested: number;
  invoices_updated: number;
  drafts_created: number;
  finished_at: string;
}> {
  return requestJson("/api/sync", { method: "POST" });
}

export function generateReminderDraft(
  invoiceId: number | string,
  forceOverwrite = false
): Promise<ReminderDraftRecord & { preserved_existing_edits?: boolean }> {
  return requestJson(`/api/invoices/${invoiceId}/reminder-draft`, {
    method: "POST",
    body: JSON.stringify({ force_overwrite: forceOverwrite }),
  });
}

export function updateReminderDraft(
  invoiceId: number | string,
  subject: string,
  body: string
): Promise<ReminderDraftRecord> {
  return requestJson(`/api/invoices/${invoiceId}/reminder-draft`, {
    method: "PATCH",
    body: JSON.stringify({ subject, body }),
  });
}

export function approveReminderDraft(
  invoiceId: number | string
): Promise<ReminderDraftRecord> {
  return requestJson(`/api/invoices/${invoiceId}/reminder-draft/approve`, {
    method: "POST",
  });
}

export interface GmailStatusResponse {
  enabled: boolean;
  connected: boolean;
  scope: string;
  query: string;
  llm_provider: string;
  is_remote_llm: boolean;
  allow_real_mail_to_remote_llm: boolean;
  remote_llm_warning: string | null;
}

export function fetchGmailStatus(): Promise<GmailStatusResponse> {
  return requestJson<GmailStatusResponse>("/api/gmail/status");
}

export function fetchGmailConnectUrl(): Promise<{ url: string }> {
  return requestJson<{ url: string }>("/api/gmail/connect-url");
}

export function disconnectGmail(): Promise<{
  disconnected: boolean;
  deleted_documents: number;
}> {
  return requestJson("/api/gmail/disconnect", {
    method: "POST",
    body: JSON.stringify({ confirm: true }),
  });
}
