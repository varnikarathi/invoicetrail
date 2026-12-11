"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import React from "react";

interface AppNavProps {
  pendingReviewCount?: number;
}

export function AppNav({ pendingReviewCount }: AppNavProps) {
  const pathname = usePathname();

  const links = [
    { href: "/", label: "Overview" },
    { href: "/invoices", label: "Invoices" },
    {
      href: "/review",
      label:
        typeof pendingReviewCount === "number"
          ? `Review (${pendingReviewCount})`
          : "Review",
    },
    { href: "/ask", label: "Ask" },
  ];

  return (
    <header className="border-b border-gray-200 bg-white">
      <div className="mx-auto flex w-full max-w-5xl flex-wrap items-center justify-between gap-x-4 gap-y-2 px-4 py-3 sm:py-4">
        <Link href="/" className="text-lg font-semibold tracking-tight text-gray-900">
          InvoiceTrail
        </Link>
        <nav aria-label="Primary navigation" className="flex flex-wrap items-center gap-4 sm:gap-6">
          {links.map((link) => {
            const active =
              link.href === "/"
                ? pathname === "/"
                : pathname.startsWith(link.href);
            return (
              <Link
                key={link.href}
                href={link.href}
                aria-current={active ? "page" : undefined}
                className={`text-sm font-medium ${
                  active
                    ? "text-accent underline underline-offset-8"
                    : "text-gray-600 hover:text-gray-900"
                }`}
              >
                {link.label}
              </Link>
            );
          })}
        </nav>
      </div>
    </header>
  );
}
