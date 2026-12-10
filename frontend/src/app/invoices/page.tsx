"use client";

import Link from "next/link";
import React, { useCallback, useEffect, useState } from "react";
import { AppNav } from "@/components/AppNav";
import { StateBox } from "@/components/StateBox";
import { StatusBadge } from "@/components/StatusBadge";
import { fetchInvoices, fetchReviewQueue, InvoiceSummary } from "@/lib/api";

const STATUS_OPTIONS = [
  { value: "all", label: "All statuses" },
  { value: "overdue", label: "Overdue" },
  { value: "unpaid", label: "Unpaid" },
  { value: "partly_paid", label: "Partly paid" },
  { value: "paid", label: "Paid" },
  { value: "review", label: "Needs review" },
];

export default function InvoicesPage() {
  const [status, setStatus] = useState("all");
  const [query, setQuery] = useState("");
  const [submittedQuery, setSubmittedQuery] = useState("");
  const [invoices, setInvoices] = useState<InvoiceSummary[]>([]);
  const [pendingCount, setPendingCount] = useState<number | undefined>(undefined);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [invRes, revRes] = await Promise.all([
        fetchInvoices(status, submittedQuery),
        fetchReviewQueue(),
      ]);
      setInvoices(invRes.invoices);
      setPendingCount(revRes.pending_count);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not load invoices.");
    } finally {
      setLoading(false);
    }
  }, [status, submittedQuery]);

  useEffect(() => {
    load();
  }, [load]);

  function handleSearchSubmit(e: React.FormEvent) {
    e.preventDefault();
    setSubmittedQuery(query);
  }

  return (
    <>
      <AppNav pendingReviewCount={pendingCount} />
      <main className="mx-auto w-full max-w-5xl space-y-6 px-4 py-6">
        <div className="flex flex-wrap items-center justify-between gap-4">
          <h1 className="text-2xl font-semibold text-gray-900">Invoices</h1>
          <span className="text-sm text-gray-600">{invoices.length} shown</span>
        </div>

        <form
          onSubmit={handleSearchSubmit}
          className="flex flex-col gap-3 rounded border border-gray-200 bg-white p-4 sm:flex-row sm:items-center"
        >
          <label className="sr-only" htmlFor="invoice-search">
            Search invoices by number or client
          </label>
          <input
            id="invoice-search"
            type="search"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            aria-label="Search by invoice number or client"
            className="flex-1 rounded border border-gray-300 bg-white px-3 py-2 text-sm text-gray-900"
          />
          <label className="sr-only" htmlFor="status-filter">
            Filter by status
          </label>
          <select
            id="status-filter"
            value={status}
            onChange={(e) => setStatus(e.target.value)}
            className="rounded border border-gray-300 bg-white px-3 py-2 text-sm text-gray-900"
          >
            {STATUS_OPTIONS.map((opt) => (
              <option key={opt.value} value={opt.value}>
                {opt.label}
              </option>
            ))}
          </select>
          <button
            type="submit"
            className="rounded bg-accent px-4 py-2 text-sm font-medium text-white hover:bg-accent-hover"
          >
            Search
          </button>
        </form>

        {loading && (
          <StateBox
            kind="loading"
            title="Loading invoices"
            detail="Fetching invoices from the backend."
          />
        )}

        {!loading && error && (
          <StateBox
            kind="error"
            title="Could not load invoices"
            detail={`Make sure the FastAPI backend is running on port 8000. (${error})`}
            onRetry={load}
          />
        )}

        {!loading && !error && invoices.length === 0 && (
          <StateBox
            kind="empty"
            title="No matching invoices"
            detail="Try clearing your search text or selecting All statuses."
            onRetry={() => {
              setQuery("");
              setSubmittedQuery("");
              setStatus("all");
            }}
          />
        )}

        {!loading && !error && invoices.length > 0 && (
          <div className="overflow-x-auto rounded border border-gray-200 bg-white">
            <table className="w-full border-collapse text-left text-sm">
              <thead>
                <tr className="border-b border-gray-200 bg-gray-50 text-xs font-medium text-gray-600">
                  <th className="px-4 py-3">Invoice #</th>
                  <th className="px-4 py-3">Client</th>
                  <th className="px-4 py-3">Due date</th>
                  <th className="px-4 py-3">Status</th>
                  <th className="px-4 py-3 text-right">Paid</th>
                  <th className="px-4 py-3 text-right">Total</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-gray-200">
                {invoices.map((inv) => (
                  <tr key={inv.id} className="hover:bg-gray-50">
                    <td className="whitespace-nowrap px-4 py-3 font-medium">
                      <Link
                        href={`/invoices/${inv.id}`}
                        className="text-accent hover:underline"
                      >
                        {inv.invoice_number}
                      </Link>
                    </td>
                    <td className="px-4 py-3 text-gray-800">{inv.client}</td>
                    <td className="whitespace-nowrap px-4 py-3 tabular-nums text-gray-600">
                      {inv.due_date}
                    </td>
                    <td className="px-4 py-3">
                      <StatusBadge
                        status={inv.status}
                        isOverdue={inv.is_overdue}
                        daysOverdue={inv.days_overdue}
                        balanceRemaining={inv.balance_remaining}
                        currency={inv.currency}
                      />
                    </td>
                    <td className="whitespace-nowrap px-4 py-3 text-right tabular-nums text-gray-700">
                      {inv.paid_amount} {inv.currency}
                    </td>
                    <td className="whitespace-nowrap px-4 py-3 text-right tabular-nums font-medium text-gray-900">
                      {inv.amount} {inv.currency}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </main>
    </>
  );
}
