import React from "react";

interface StatusBadgeProps {
  status: "unpaid" | "partly_paid" | "paid" | "overdue" | "review";
  isOverdue?: boolean;
  daysOverdue?: number;
  balanceRemaining?: string;
  currency?: string;
}

const STYLE_MAP: Record<StatusBadgeProps["status"], string> = {
  paid: "border-emerald-200 bg-emerald-50 text-emerald-800",
  partly_paid: "border-amber-200 bg-amber-50 text-amber-900",
  overdue: "border-red-200 bg-red-50 text-red-800",
  unpaid: "border-gray-200 bg-gray-100 text-gray-800",
  review: "border-orange-200 bg-orange-50 text-orange-900",
};

export function StatusBadge({
  status,
  isOverdue = false,
  daysOverdue = 0,
  balanceRemaining,
  currency,
}: StatusBadgeProps) {
  let label = "Unpaid";
  if (status === "paid") label = "Paid";
  else if (status === "partly_paid") label = "Partly paid";
  else if (status === "overdue") label = `Overdue by ${daysOverdue} days`;
  else if (status === "review") label = "Needs review";

  const showPartlyOverdueNote =
    status === "partly_paid" && isOverdue && daysOverdue > 0;

  return (
    <div className="inline-flex flex-col items-start gap-1">
      <span
        className={`inline-block rounded border px-2 py-0.5 text-xs font-medium ${STYLE_MAP[status]}`}
      >
        {label}
      </span>
      {showPartlyOverdueNote && (
        <span className="text-xs text-red-800">
          Overdue by {daysOverdue} days
          {balanceRemaining && currency ? `, ${balanceRemaining} ${currency} remaining` : ""}
        </span>
      )}
    </div>
  );
}
