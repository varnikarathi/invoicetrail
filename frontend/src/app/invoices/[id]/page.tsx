"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import React, { useCallback, useEffect, useState } from "react";
import { AppNav } from "@/components/AppNav";
import { StateBox } from "@/components/StateBox";
import { StatusBadge } from "@/components/StatusBadge";
import {
  approveReminderDraft,
  fetchInvoiceDetail,
  fetchReviewQueue,
  generateReminderDraft,
  InvoiceDetail,
  updateReminderDraft,
} from "@/lib/api";

export default function InvoiceDetailPage() {
  const params = useParams<{ id: string }>();
  const [invoice, setInvoice] = useState<InvoiceDetail | null>(null);
  const [pendingCount, setPendingCount] = useState<number | undefined>(undefined);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [draftSubject, setDraftSubject] = useState("");
  const [draftBody, setDraftBody] = useState("");
  const [draftBusy, setDraftBusy] = useState(false);
  const [draftError, setDraftError] = useState<string | null>(null);
  const [copied, setCopied] = useState(false);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [detail, rev] = await Promise.all([
        fetchInvoiceDetail(params.id),
        fetchReviewQueue(),
      ]);
      setInvoice(detail);
      if (detail.reminder_draft) {
        setDraftSubject(detail.reminder_draft.subject);
        setDraftBody(detail.reminder_draft.body);
      }
      setPendingCount(rev.pending_count);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not load invoice.");
    } finally {
      setLoading(false);
    }
  }, [params.id]);

  useEffect(() => {
    load();
  }, [load]);

  async function handleGenerate(force = false) {
    if (!invoice) return;
    if (
      !force &&
      invoice.reminder_draft &&
      invoice.reminder_draft.status !== "draft"
    ) {
      const ok = window.confirm(
        "Regenerating will replace your edited or approved draft. Continue?"
      );
      if (!ok) return;
      force = true;
    }
    setDraftBusy(true);
    setDraftError(null);
    try {
      const res = await generateReminderDraft(invoice.id, force);
      setInvoice({ ...invoice, reminder_draft: res });
      setDraftSubject(res.subject);
      setDraftBody(res.body);
    } catch (err) {
      setDraftError(err instanceof Error ? err.message : "Could not generate draft.");
    } finally {
      setDraftBusy(false);
    }
  }

  async function handleSaveEdits() {
    if (!invoice) return;
    setDraftBusy(true);
    setDraftError(null);
    try {
      const res = await updateReminderDraft(invoice.id, draftSubject, draftBody);
      setInvoice({ ...invoice, reminder_draft: res });
    } catch (err) {
      setDraftError(err instanceof Error ? err.message : "Could not save draft.");
    } finally {
      setDraftBusy(false);
    }
  }

  async function handleApprove() {
    if (!invoice) return;
    setDraftBusy(true);
    setDraftError(null);
    try {
      const res = await approveReminderDraft(invoice.id);
      setInvoice({ ...invoice, reminder_draft: res });
    } catch (err) {
      setDraftError(err instanceof Error ? err.message : "Could not approve draft.");
    } finally {
      setDraftBusy(false);
    }
  }

  async function handleCopy() {
    const text = `Subject: ${draftSubject}\n\n${draftBody}`;
    try {
      await navigator.clipboard.writeText(text);
      setCopied(true);
      setTimeout(() => setCopied(false), 2000);
    } catch {
      setDraftError("Clipboard copy failed. Select and copy the text manually.");
    }
  }

  return (
    <>
      <AppNav pendingReviewCount={pendingCount} />
      <main className="mx-auto w-full max-w-5xl space-y-6 px-4 py-6">
        <div className="flex flex-wrap items-center justify-between gap-4">
          <Link href="/invoices" className="text-sm font-medium text-accent hover:underline">
            Back to Invoices
          </Link>
        </div>

        {loading && (
          <StateBox
            kind="loading"
            title="Loading invoice"
            detail="Fetching invoice amounts, payment history, and source documents."
          />
        )}

        {!loading && error && (
          <StateBox
            kind="error"
            title="Could not load invoice"
            detail={`Check that this invoice exists and the backend is running. (${error})`}
            onRetry={load}
          />
        )}

        {!loading && !error && invoice && (
          <>
            <section className="rounded border border-gray-200 bg-white p-6">
              <div className="flex flex-wrap items-start justify-between gap-4">
                <div>
                  <h1 className="text-2xl font-semibold text-gray-900">
                    {invoice.invoice_number}
                  </h1>
                  <p className="mt-1 text-sm text-gray-600">
                    {invoice.client} · Issued {invoice.issue_date} · Due {invoice.due_date}
                  </p>
                </div>
                <StatusBadge
                  status={invoice.status}
                  isOverdue={invoice.is_overdue}
                  daysOverdue={invoice.days_overdue}
                  balanceRemaining={invoice.balance_remaining}
                  currency={invoice.currency}
                />
              </div>

              <div className="mt-6 grid grid-cols-1 gap-4 border-t border-gray-200 pt-4 sm:grid-cols-3">
                <div>
                  <div className="text-xs text-gray-600">Total billed</div>
                  <div className="mt-1 tabular-nums text-lg font-semibold text-gray-900">
                    {invoice.amount} {invoice.currency}
                  </div>
                </div>
                <div>
                  <div className="text-xs text-gray-600">Paid</div>
                  <div className="mt-1 tabular-nums text-lg font-semibold text-gray-900">
                    {invoice.paid_amount} {invoice.currency}
                  </div>
                </div>
                <div>
                  <div className="text-xs text-gray-600">Balance remaining</div>
                  <div className="mt-1 tabular-nums text-lg font-semibold text-gray-900">
                    {invoice.balance_remaining} {invoice.currency}
                  </div>
                </div>
              </div>
            </section>

            <section className="space-y-2">
              <h2 className="text-lg font-semibold text-gray-900">Payment history</h2>
              {invoice.payments.length === 0 ? (
                <StateBox
                  kind="empty"
                  title="No payments recorded"
                  detail="No trusted payments have been applied to this invoice yet."
                />
              ) : (
                <div className="overflow-x-auto rounded border border-gray-200 bg-white">
                  <table className="w-full border-collapse text-left text-sm">
                    <thead>
                      <tr className="border-b border-gray-200 bg-gray-50 text-xs font-medium text-gray-600">
                        <th className="px-4 py-3">Date</th>
                        <th className="px-4 py-3">Reference</th>
                        <th className="px-4 py-3">State</th>
                        <th className="px-4 py-3 text-right">Amount</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-gray-200">
                      {invoice.payments.map((p) => (
                        <tr key={p.id}>
                          <td className="whitespace-nowrap px-4 py-3 tabular-nums text-gray-700">
                            {p.payment_date}
                          </td>
                          <td className="px-4 py-3 text-gray-800">
                            {p.payment_reference || "None stated"}
                          </td>
                          <td className="px-4 py-3 text-gray-700">
                            {p.is_duplicate ? "Duplicate (ignored)" : p.status}
                          </td>
                          <td className="whitespace-nowrap px-4 py-3 text-right tabular-nums font-medium text-gray-900">
                            {p.amount} {p.currency}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </section>

            <section id="reminder" className="space-y-3 rounded border border-gray-200 bg-white p-6">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <h2 className="text-lg font-semibold text-gray-900">Reminder draft</h2>
                {invoice.reminder_draft && (
                  <span className="rounded border border-gray-200 bg-gray-50 px-2 py-0.5 text-xs font-medium text-gray-800">
                    Status: {invoice.reminder_draft.status}
                  </span>
                )}
              </div>

              {draftError && (
                <div
                  role="alert"
                  className="rounded border border-red-300 bg-red-50 p-3 text-sm text-red-900"
                >
                  {draftError}
                </div>
              )}

              {!invoice.draft_eligibility.eligible ? (
                <p className="text-sm text-gray-600">
                  {invoice.draft_eligibility.reason || "Not eligible for a reminder."}
                </p>
              ) : !invoice.reminder_draft ? (
                <div className="space-y-3">
                  <p className="text-sm text-gray-600">
                    Draft a reminder for {invoice.draft_eligibility.client_email}. InvoiceTrail
                    never sends email automatically.
                  </p>
                  <button
                    type="button"
                    disabled={draftBusy}
                    onClick={() => handleGenerate(false)}
                    className="rounded bg-accent px-4 py-2 text-sm font-medium text-white hover:bg-accent-hover disabled:opacity-50"
                  >
                    {draftBusy ? "Generating..." : "Generate reminder draft"}
                  </button>
                </div>
              ) : (
                <div className="space-y-4">
                  <div className="text-xs text-gray-600">
                    To: {invoice.reminder_draft.recipient_email} · The app never sends email itself.
                  </div>
                  <div className="space-y-1">
                    <label htmlFor="draft-subject" className="block text-xs font-medium text-gray-700">
                      Subject
                    </label>
                    <input
                      id="draft-subject"
                      type="text"
                      value={draftSubject}
                      onChange={(e) => setDraftSubject(e.target.value)}
                      className="w-full rounded border border-gray-300 bg-white px-3 py-2 text-sm text-gray-900"
                    />
                  </div>
                  <div className="space-y-1">
                    <label htmlFor="draft-body" className="block text-xs font-medium text-gray-700">
                      Message
                    </label>
                    <textarea
                      id="draft-body"
                      rows={6}
                      value={draftBody}
                      onChange={(e) => setDraftBody(e.target.value)}
                      className="w-full rounded border border-gray-300 bg-white px-3 py-2 text-sm text-gray-900"
                    />
                  </div>
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div className="flex flex-wrap items-center gap-2">
                      <button
                        type="button"
                        disabled={draftBusy}
                        onClick={handleSaveEdits}
                        className="rounded border border-gray-300 bg-white px-3 py-2 text-sm font-medium text-gray-900 hover:bg-gray-50 disabled:opacity-50"
                      >
                        Save edits
                      </button>
                      <button
                        type="button"
                        disabled={draftBusy}
                        onClick={() => handleGenerate(false)}
                        className="rounded border border-gray-300 bg-white px-3 py-2 text-sm font-medium text-gray-900 hover:bg-gray-50 disabled:opacity-50"
                      >
                        Regenerate
                      </button>
                      <button
                        type="button"
                        onClick={handleCopy}
                        className="rounded border border-gray-300 bg-white px-3 py-2 text-sm font-medium text-gray-900 hover:bg-gray-50"
                      >
                        {copied ? "Copied" : "Copy"}
                      </button>
                      <a
                        href={`mailto:${encodeURIComponent(invoice.reminder_draft.recipient_email)}?subject=${encodeURIComponent(draftSubject)}&body=${encodeURIComponent(draftBody)}`}
                        className="rounded border border-gray-300 bg-white px-3 py-2 text-sm font-medium text-gray-900 hover:bg-gray-50"
                      >
                        Open in mail app
                      </a>
                    </div>
                    <button
                      type="button"
                      disabled={draftBusy || invoice.reminder_draft.status === "approved"}
                      onClick={handleApprove}
                      className="rounded bg-accent px-4 py-2 text-sm font-medium text-white hover:bg-accent-hover disabled:opacity-50"
                    >
                      {invoice.reminder_draft.status === "approved" ? "Approved" : "Approve draft"}
                    </button>
                  </div>
                </div>
              )}
            </section>

            <section id="sources" className="space-y-2">
              <h2 className="text-lg font-semibold text-gray-900">Source documents</h2>
              <div className="space-y-3">
                {invoice.source_documents.map((doc) => (
                  <details
                    key={doc.id}
                    className="rounded border border-gray-200 bg-white p-4"
                  >
                    <summary className="cursor-pointer break-words text-sm font-medium text-gray-900">
                      {doc.subject || doc.filename} ·{" "}
                      <span className="font-normal text-gray-600">
                        {doc.source_type.toUpperCase()} from {doc.sender || "local file"}
                        {!doc.trusted_sender ? " (untrusted sender)" : ""}
                      </span>
                    </summary>
                    <pre className="mt-3 whitespace-pre-wrap break-words border-t border-gray-100 pt-3 font-sans text-xs text-gray-700">
                      {doc.raw_text}
                    </pre>
                  </details>
                ))}
              </div>
            </section>
          </>
        )}
      </main>
    </>
  );
}
