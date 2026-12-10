import React from "react";

interface StateBoxProps {
  kind: "loading" | "empty" | "error";
  title: string;
  detail: string;
  onRetry?: () => void;
}

export function StateBox({ kind, title, detail, onRetry }: StateBoxProps) {
  const borderColor =
    kind === "error" ? "border-red-200 bg-red-50" : "border-gray-200 bg-white";

  return (
    <div className={`rounded border p-6 ${borderColor}`} role={kind === "error" ? "alert" : "status"}>
      <h2 className="text-sm font-semibold text-gray-900">{title}</h2>
      <p className="mt-1 text-sm text-gray-600">{detail}</p>
      {onRetry && (
        <button
          type="button"
          onClick={onRetry}
          className="mt-4 rounded border border-gray-300 bg-white px-3 py-1.5 text-sm font-medium text-gray-900 hover:bg-gray-50"
        >
          Retry
        </button>
      )}
    </div>
  );
}
