"use client";

export default function GlobalError({
  error,
  reset,
}: {
  error: Error & { digest?: string };
  reset: () => void;
}) {
  return (
    <div
      role="alert"
      className="rounded-xl border border-rose-200 bg-rose-50 p-6 text-rose-900 shadow-sm"
    >
      <h2 className="text-lg font-semibold">Something went wrong</h2>
      <p className="mt-1 text-sm">{error.message || "Unexpected rendering error."}</p>
      <button
        type="button"
        onClick={reset}
        className="mt-4 rounded-lg bg-rose-700 px-3.5 py-1.5 text-sm font-medium text-white hover:bg-rose-800"
      >
        Try again
      </button>
    </div>
  );
}
