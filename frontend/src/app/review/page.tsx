"use client";

import Link from "next/link";
import React, { useCallback, useEffect, useState } from "react";
import { AppNav } from "@/components/AppNav";
import { StateBox } from "@/components/StateBox";
import { StatusBadge } from "@/components/StatusBadge";
import { fetchReviewQueue, postReviewDecision, ReviewItemRecord } from "@/lib/api";

export default function ReviewPage() {
  const [items, setItems] = useState<ReviewItemRecord[]>([]);
  const [loading, setLoading] = useState(true);
  const [submitting, setSubmitting] = useState(false);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [actionError, setActionError] = useState<string | null>(null);

  const load = useCallback(async () => {
    setLoading(true);
    setLoadError(null);
    setActionError(null);
    try {
      const res = await fetchReviewQueue();
      setItems(res.items);
    } catch (err) {
      setLoadError(err instanceof Error ? err.message : "Could not load review queue.");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  const current = items[0] ?? null;

  async function handleDecision(decision: "confirmed" | "rejected") {
    if (!current) return;
    setSubmitting(true);
    setActionError(null);
    try {
      await postReviewDecision(current.id, decision);
      setItems((prev) => prev.slice(1));
    } catch (err) {
      setActionError(
        err instanceof Error ? err.message : "Could not save decision. Please try again."
      );
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <>
      <AppNav pendingReviewCount={items.length} />
      <main className="mx-auto w-full max-w-5xl space-y-6 px-4 py-6">
        <div className="flex flex-wrap items-center justify-between gap-4">
          <h1 className="text-2xl font-semibold text-gray-900">Review</h1>
          {items.length > 0 && (
            <span className="text-sm text-gray-600">
              1 of {items.length} items to review
            </span>
          )}
        </div>

        {loading && (
          <StateBox
            kind="loading"
            title="Loading review queue"
            detail="Fetching uncertain matches and flagged emails."
          />
        )}

        {!loading && loadError && (
          <StateBox
            kind="error"
            title="Could not load review queue"
            detail={`Make sure the FastAPI backend is running on port 8000. (${loadError})`}
            onRetry={load}
          />
        )}

        {!loading && !loadError && !current && (
          <StateBox
            kind="empty"
            title="Review queue is clear"
            detail="All uncertain matches and flagged emails have been resolved. View your Invoices or Overview for current balances."
          />
        )}

        {!loading && !loadError && current && (
          <div className="space-y-4">
            <div className="rounded border border-gray-200 bg-white p-4">
              <div className="text-xs font-medium uppercase tracking-wide text-gray-600">
                Why this needs review
              </div>
              <p className="mt-1 text-sm font-medium text-gray-900">{current.reason}</p>
            </div>

            {current.is_untrusted_sender && (
              <div
                role="alert"
                className="rounded border border-red-300 bg-red-50 p-4 text-sm text-red-900"
              >
                <strong>Untrusted sender warning:</strong> The sender domain (
                <code className="font-mono">{current.email.sender || "unknown"}</code>) is
                not in your trusted sender list. Only confirm if you have verified this
                payment in your bank account.
              </div>
            )}

            <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
              <section className="min-w-0 rounded border border-gray-200 bg-white p-4">
                <h2 className="text-sm font-semibold text-gray-900">Incoming email</h2>
                <dl className="mt-3 space-y-2 text-sm">
                  <div className="flex flex-wrap justify-between gap-x-2 gap-y-0.5">
                    <dt className="text-gray-600">From</dt>
                    <dd className="break-all text-right font-medium text-gray-900">
                      {current.email.sender || "Unknown"}
                    </dd>
                  </div>
                  <div className="flex flex-wrap justify-between gap-x-2 gap-y-0.5">
                    <dt className="text-gray-600">Subject</dt>
                    <dd className="break-words text-right text-gray-900">
                      {current.email.subject || current.email.filename}
                    </dd>
                  </div>
                  <div className="flex justify-between gap-2">
                    <dt className="text-gray-600">Extracted amount</dt>
                    <dd className="tabular-nums text-right font-medium text-gray-900">
                      {current.evidence.amount} {current.evidence.currency}
                    </dd>
                  </div>
                  <div className="flex justify-between gap-2">
                    <dt className="text-gray-600">Payment date</dt>
                    <dd className="tabular-nums text-right text-gray-900">
                      {current.evidence.payment_date}
                    </dd>
                  </div>
                  <div className="flex justify-between gap-2">
                    <dt className="text-gray-600">Reference</dt>
                    <dd className="text-right text-gray-900">
                      {current.evidence.payment_reference || "None stated"}
                    </dd>
                  </div>
                </dl>
                <pre className="mt-4 whitespace-pre-wrap break-words border-t border-gray-200 pt-3 font-sans text-xs text-gray-700">
                  {current.email.raw_text}
                </pre>
              </section>

              <section className="min-w-0 rounded border border-gray-200 bg-white p-4">
                <h2 className="text-sm font-semibold text-gray-900">Candidate invoice</h2>
                {current.candidate_invoice ? (
                  <dl className="mt-3 space-y-2 text-sm">
                    <div className="flex justify-between gap-2">
                      <dt className="text-gray-600">Invoice #</dt>
                      <dd className="font-medium text-gray-900">
                        <Link
                          href={`/invoices/${current.candidate_invoice.id}`}
                          className="text-accent hover:underline"
                        >
                          {current.candidate_invoice.invoice_number}
                        </Link>
                      </dd>
                    </div>
                    <div className="flex justify-between gap-2">
                      <dt className="text-gray-600">Client</dt>
                      <dd className="text-gray-900">{current.candidate_invoice.client}</dd>
                    </div>
                    <div className="flex justify-between gap-2">
                      <dt className="text-gray-600">Due date</dt>
                      <dd className="tabular-nums text-gray-900">
                        {current.candidate_invoice.due_date}
                      </dd>
                    </div>
                    <div className="flex justify-between gap-2">
                      <dt className="text-gray-600">Total billed</dt>
                      <dd className="tabular-nums text-gray-900">
                        {current.candidate_invoice.amount}{" "}
                        {current.candidate_invoice.currency}
                      </dd>
                    </div>
                    <div className="flex justify-between gap-2">
                      <dt className="text-gray-600">Remaining</dt>
                      <dd className="tabular-nums font-medium text-gray-900">
                        {current.candidate_invoice.balance_remaining}{" "}
                        {current.candidate_invoice.currency}
                      </dd>
                    </div>
                    <div className="flex items-start justify-between gap-2 pt-1">
                      <dt className="text-gray-600">Current status</dt>
                      <dd>
                        <StatusBadge
                          status={current.candidate_invoice.status}
                          isOverdue={current.candidate_invoice.is_overdue}
                          daysOverdue={current.candidate_invoice.days_overdue}
                          balanceRemaining={current.candidate_invoice.balance_remaining}
                          currency={current.candidate_invoice.currency}
                        />
                      </dd>
                    </div>
                  </dl>
                ) : (
                  <p className="mt-3 text-sm text-gray-600">
                    No matching open invoice was found automatically. Reject to ignore this
                    payment email.
                  </p>
                )}
              </section>
            </div>

            {actionError && (
              <div
                role="alert"
                className="flex flex-wrap items-center justify-between gap-2 rounded border border-red-300 bg-red-50 p-4 text-sm text-red-900"
              >
                <span>
                  <strong>Could not save decision:</strong> {actionError}
                </span>
                <button
                  type="button"
                  onClick={() => setActionError(null)}
                  className="rounded border border-red-300 bg-white px-2.5 py-1 text-xs font-medium text-red-900 hover:bg-red-100"
                >
                  Dismiss
                </button>
              </div>
            )}

            <div className="flex flex-wrap items-center justify-end gap-3 border-t border-gray-200 pt-4">
              <button
                type="button"
                disabled={submitting}
                onClick={() => handleDecision("rejected")}
                className="rounded border border-gray-300 bg-white px-4 py-2 text-sm font-medium text-gray-900 hover:bg-gray-50 disabled:opacity-50"
              >
                Reject
              </button>
              <button
                type="button"
                disabled={submitting || !current.candidate_invoice}
                onClick={() => handleDecision("confirmed")}
                className="rounded bg-accent px-4 py-2 text-sm font-medium text-white hover:bg-accent-hover disabled:opacity-50"
              >
                Confirm match
              </button>
            </div>
          </div>
        )}
      </main>
    </>
  );
}
