interface StatusBadgeProps {
  label: string;
  variant: "ok" | "error" | "loading";
}

const VARIANT_CLASSES: Record<StatusBadgeProps["variant"], string> = {
  ok: "bg-emerald-50 text-emerald-800 border-emerald-200",
  error: "bg-rose-50 text-rose-800 border-rose-200",
  loading: "bg-slate-100 text-slate-600 border-slate-200",
};

const DOT_CLASSES: Record<StatusBadgeProps["variant"], string> = {
  ok: "bg-emerald-500",
  error: "bg-rose-500",
  loading: "bg-slate-400 animate-pulse",
};

export function StatusBadge({ label, variant }: StatusBadgeProps) {
  return (
    <span
      className={`inline-flex items-center gap-1.5 rounded-full border px-2.5 py-0.5 text-xs font-medium ${VARIANT_CLASSES[variant]}`}
    >
      <span className={`h-2 w-2 rounded-full ${DOT_CLASSES[variant]}`} aria-hidden="true" />
      {label}
    </span>
  );
}
