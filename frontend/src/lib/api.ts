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

export interface InvoiceDetail extends InvoiceSummary {
  issue_date: string;
  payments: PaymentRecord[];
  source_documents: SourceDocRecord[];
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
