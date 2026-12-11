"use client";

import Link from "next/link";
import React, { useEffect, useState } from "react";
import { AppNav } from "@/components/AppNav";
import { StateBox } from "@/components/StateBox";
import { AskResponse, fetchReviewQueue, postAsk } from "@/lib/api";

const MAX_LEN = 300;

export default function AskPage() {
  const [question, setQuestion] = useState("");
  const [pendingCount, setPendingCount] = useState<number | undefined>(undefined);
  const [result, setResult] = useState<AskResponse | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    fetchReviewQueue()
      .then((res) => setPendingCount(res.pending_count))
      .catch(() => {});
  }, []);

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    const trimmed = question.trim();
    if (!trimmed) {
      setError("Enter a question about your invoices, payments, or emails.");
      return;
    }
    if (trimmed.length > MAX_LEN) {
      setError(`Question must be ${MAX_LEN} characters or fewer.`);
      return;
    }

    setLoading(true);
    setError(null);
    try {
      const res = await postAsk(trimmed);
      setResult(res);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not process question.");
    } finally {
      setLoading(false);
    }
  }

  return (
    <>
      <AppNav pendingReviewCount={pendingCount} />
      <main className="mx-auto w-full max-w-5xl space-y-6 px-4 py-6">
        <div className="flex flex-wrap items-center justify-between gap-4">
          <h1 className="text-2xl font-semibold text-gray-900">Ask</h1>
          <span className="tabular-nums text-xs text-gray-600">
            {question.trim().length}/{MAX_LEN} characters
          </span>
        </div>

        <form
          onSubmit={handleSubmit}
          className="flex flex-col gap-3 rounded border border-gray-200 bg-white p-4 sm:flex-row sm:items-end"
        >
          <div className="flex-1 space-y-1">
            <label
              htmlFor="ask-input"
              className="block text-xs font-medium text-gray-700"
            >
              Question about invoices, payments, or stored emails
            </label>
            <input
              id="ask-input"
              type="text"
              value={question}
              onChange={(e) => setQuestion(e.target.value)}
              maxLength={MAX_LEN + 20}
              className="w-full rounded border border-gray-300 bg-white px-3 py-2 text-sm text-gray-900"
            />
          </div>
          <button
            type="submit"
            disabled={loading}
            className="rounded bg-accent px-4 py-2 text-sm font-medium text-white hover:bg-accent-hover disabled:opacity-50"
          >
            {loading ? "Checking..." : "Ask"}
          </button>
        </form>

        {loading && (
          <StateBox
            kind="loading"
            title="Checking invoices and emails"
            detail="Running your question against stored records."
          />
        )}

        {!loading && error && (
          <StateBox
            kind="error"
            title="Could not answer question"
            detail={error}
          />
        )}

        {!loading && !error && !result && (
          <StateBox
            kind="empty"
            title="Ask a question"
            detail="Examples: What is the total overdue? · Unpaid invoices for Riverstone Media · What is the status of INV-2026-007? · Payments received last month"
          />
        )}

        {!loading && !error && result && (
          <section
            aria-label="Answer"
            className="space-y-4 rounded border border-gray-200 bg-white p-6"
          >
            <div>
              <h2 className="text-xs font-medium uppercase tracking-wide text-gray-600">
                Answer
              </h2>
              <p className="mt-2 whitespace-pre-wrap break-words text-sm text-gray-900">
                {result.answer}
              </p>
            </div>

            {result.citations.length > 0 && (
              <div className="border-t border-gray-200 pt-4">
                <h3 className="text-xs font-medium uppercase tracking-wide text-gray-600">
                  Sources
                </h3>
                <ul className="mt-2 space-y-2 text-sm">
                  {result.citations.map((c, idx) => (
                    <li
                      key={`${c.source_type}-${c.id}-${idx}`}
                      className="rounded border border-gray-100 bg-gray-50 p-3"
                    >
                      <div className="font-medium text-gray-900">
                        {c.href ? (
                          <Link href={c.href} className="text-accent hover:underline">
                            {c.label}
                          </Link>
                        ) : (
                          <span>{c.label}</span>
                        )}
                      </div>
                      <p className="mt-1 break-words text-xs text-gray-700">
                        {c.snippet}
                      </p>
                    </li>
                  ))}
                </ul>
              </div>
            )}
          </section>
        )}
      </main>
    </>
  );
}
