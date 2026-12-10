"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import React, { useCallback, useEffect, useState } from "react";
import { AppNav } from "@/components/AppNav";
import { StateBox } from "@/components/StateBox";
import { StatusBadge } from "@/components/StatusBadge";
import { fetchInvoiceDetail, fetchReviewQueue, InvoiceDetail } from "@/lib/api";

export default function InvoiceDetailPage() {
  const params = useParams<{ id: string }>();
  const [invoice, setInvoice] = useState<InvoiceDetail | null>(null);
  const [pendingCount, setPendingCount] = useState<number | undefined>(undefined);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [detail, rev] = await Promise.all([
        fetchInvoiceDetail(params.id),
        fetchReviewQueue(),
      ]);
      setInvoice(detail);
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

            <section className="space-y-2">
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
