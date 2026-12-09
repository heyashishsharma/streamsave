"use client";

type AgeGateModalProps = {
  open: boolean;
  onCancel: () => void;
  onConfirm: () => void;
};

export function AgeGateModal({ open, onCancel, onConfirm }: AgeGateModalProps) {
  if (!open) return null;

  return (
    <div
      role="dialog"
      aria-modal="true"
      aria-labelledby="age-gate-title"
      className="fixed inset-0 z-50 flex items-center justify-center bg-black/80 p-4 backdrop-blur-sm"
    >
      <div className="w-full max-w-sm space-y-4 rounded-2xl border border-zinc-800 bg-zinc-950 p-6 shadow-2xl">
        <div className="space-y-1.5">
          <span className="inline-block rounded-full border border-amber-800 bg-amber-950/70 px-2.5 py-0.5 text-xs font-medium text-amber-300">
            18+ Content Notice
          </span>
          <h3 id="age-gate-title" className="text-lg font-semibold text-zinc-100">
            Confirm Age &amp; Permission
          </h3>
        </div>
        <p className="text-sm leading-relaxed text-zinc-400">
          This media is marked age-restricted or comes from an external 18+ site. Please confirm that
          you are at least 18 years old and permitted to access and save this content locally.
        </p>
        <div className="flex justify-end gap-2 pt-2">
          <button
            type="button"
            onClick={onCancel}
            className="rounded-lg bg-zinc-800 px-4 py-2 text-sm font-medium text-zinc-200 hover:bg-zinc-700"
          >
            Cancel
          </button>
          <button
            type="button"
            onClick={onConfirm}
            className="rounded-lg bg-white px-4 py-2 text-sm font-semibold text-black hover:bg-zinc-200"
          >
            I am 18+
          </button>
        </div>
      </div>
    </div>
  );
}
