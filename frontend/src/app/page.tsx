"use client";

import Link from "next/link";
import React, { useCallback, useEffect, useState } from "react";
import { AppNav } from "@/components/AppNav";
import { StateBox } from "@/components/StateBox";
import { StatusBadge } from "@/components/StatusBadge";
import { fetchOverview, OverviewResponse } from "@/lib/api";

export default function OverviewPage() {
  const [data, setData] = useState<OverviewResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await fetchOverview();
      setData(res);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not load overview.");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  return (
    <>
      <AppNav pendingReviewCount={data?.pending_review_count} />
      <main className="mx-auto w-full max-w-5xl space-y-6 px-4 py-6">
        <div className="flex flex-wrap items-center justify-between gap-4">
          <h1 className="text-2xl font-semibold text-gray-900">Overview</h1>
          {data && data.pending_review_count > 0 ? (
            <Link
              href="/review"
              className="rounded bg-accent px-4 py-2 text-sm font-medium text-white hover:bg-accent-hover"
            >
              Review next ({data.pending_review_count})
            </Link>
          ) : (
            <Link
              href="/invoices"
              className="rounded bg-accent px-4 py-2 text-sm font-medium text-white hover:bg-accent-hover"
            >
              View all invoices
            </Link>
          )}
        </div>

        {loading && (
          <StateBox
            kind="loading"
            title="Loading overview"
            detail="Fetching invoice balances and overdue items from the backend."
          />
        )}

        {!loading && error && (
          <StateBox
            kind="error"
            title="Could not load overview"
            detail={`Make sure the FastAPI backend is running on port 8000. (${error})`}
            onRetry={load}
          />
        )}

        {!loading && !error && data && (
          <>
            <section aria-label="Totals by currency" className="space-y-2">
              <h2 className="text-xs font-medium uppercase tracking-wide text-gray-600">
                Balances by currency
              </h2>
              {data.totals_by_currency.length === 0 ? (
                <StateBox
                  kind="empty"
                  title="No outstanding balances"
                  detail="All recorded invoices are paid."
                />
              ) : (
                <div className="grid grid-cols-1 gap-4 sm:grid-cols-3">
                  {data.totals_by_currency.map((row) => (
                    <div
                      key={row.currency}
                      className="rounded border border-gray-200 bg-white p-4"
                    >
                      <div className="text-xs font-medium text-gray-600">
                        {row.currency}
                      </div>
                      <div className="mt-2 flex items-baseline justify-between gap-2">
                        <span className="text-xs text-gray-600">
                          Outstanding ({row.outstanding_count})
                        </span>
                        <span className="tabular-nums text-lg font-semibold text-gray-900">
                          {row.outstanding_total} {row.currency}
                        </span>
                      </div>
                      <div className="mt-2 flex items-baseline justify-between gap-2 border-t border-gray-100 pt-2">
                        <span className="text-xs text-red-800">
                          Overdue ({row.overdue_count})
                        </span>
                        <span className="tabular-nums text-sm font-semibold text-red-800">
                          {row.overdue_total} {row.currency}
                        </span>
                      </div>
                    </div>
                  ))}
                </div>
              )}
            </section>

            <section aria-label="Needs attention" className="space-y-2">
              <h2 className="text-lg font-semibold text-gray-900">Needs attention</h2>
              {data.needs_attention.length === 0 ? (
                <StateBox
                  kind="empty"
                  title="Nothing needs attention"
                  detail="No overdue or flagged invoices right now. Check the Invoices tab for full history."
                />
              ) : (
                <div className="overflow-x-auto rounded border border-gray-200 bg-white">
                  <table className="w-full border-collapse text-left text-sm">
                    <thead>
                      <tr className="border-b border-gray-200 bg-gray-50 text-xs font-medium text-gray-600">
                        <th className="px-4 py-3">Invoice</th>
                        <th className="px-4 py-3">Client</th>
                        <th className="px-4 py-3">Status</th>
                        <th className="px-4 py-3 text-right">Remaining</th>
                        <th className="px-4 py-3 text-right">Action</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-gray-200">
                      {data.needs_attention.map((inv) => (
                        <tr key={inv.id} className="hover:bg-gray-50">
                          <td className="whitespace-nowrap px-4 py-3 font-medium text-gray-900">
                            {inv.invoice_number}
                          </td>
                          <td className="px-4 py-3 text-gray-700">{inv.client}</td>
                          <td className="px-4 py-3">
                            <StatusBadge
                              status={inv.status}
                              isOverdue={inv.is_overdue}
                              daysOverdue={inv.days_overdue}
                              balanceRemaining={inv.balance_remaining}
                              currency={inv.currency}
                            />
                          </td>
                          <td className="whitespace-nowrap px-4 py-3 text-right tabular-nums font-medium text-gray-900">
                            {inv.balance_remaining} {inv.currency}
                          </td>
                          <td className="whitespace-nowrap px-4 py-3 text-right">
                            <Link
                              href={`/invoices/${inv.id}`}
                              className="text-sm font-medium text-accent hover:underline"
                            >
                              Open
                            </Link>
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </section>
          </>
        )}
      </main>
    </>
  );
}
