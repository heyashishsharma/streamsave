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
      className="fixed inset-0 z-50 flex items-center justify-center bg-black/70 p-4 backdrop-blur-md dark:bg-black/85"
    >
      <div className="w-full max-w-md space-y-5 rounded-lg border border-zinc-200 bg-white p-6 shadow-2xl dark:border-zinc-800 dark:bg-[#0d0d11] dark:shadow-[0_24px_80px_rgba(0,0,0,0.85)]">
        <div className="space-y-2">
          <span className="font-saint-condensed inline-flex items-center gap-1.5 rounded border border-amber-300 bg-amber-50 px-2.5 py-0.5 text-xs tracking-wider text-amber-800 uppercase dark:border-amber-700/60 dark:bg-amber-950/60 dark:text-amber-300">
            18+ Content Gate
          </span>
          <h3
            id="age-gate-title"
            className="font-saint-expanded text-lg tracking-wide text-zinc-900 uppercase dark:text-white"
          >
            Confirm Age &amp; Access
          </h3>
        </div>
        <p className="text-sm leading-relaxed text-zinc-600 dark:text-zinc-400">
          This media is marked age-restricted or originates from an external 18+ source. Confirm
          that you are at least 18 years old and authorized to access and save this file locally.
        </p>
        <div className="flex justify-end gap-2.5 border-t border-zinc-200 pt-4 dark:border-zinc-800/80">
          <button
            type="button"
            onClick={onCancel}
            className="font-saint inline-flex cursor-pointer items-center justify-center rounded-md border border-zinc-300 bg-zinc-100 px-4 py-2.5 pt-[11px] pb-[9px] text-sm leading-none tracking-wide text-zinc-800 transition hover:bg-zinc-200 dark:border-zinc-700 dark:bg-zinc-900 dark:text-zinc-200 dark:hover:bg-zinc-800"
          >
            Cancel
          </button>
          <button
            type="button"
            onClick={onConfirm}
            className="font-saint inline-flex cursor-pointer items-center justify-center rounded-md bg-zinc-900 px-5 py-2.5 pt-[11px] pb-[9px] text-sm leading-none tracking-wide text-white transition hover:bg-zinc-800 dark:bg-white dark:text-black dark:hover:bg-zinc-200"
          >
            I am 18+
          </button>
        </div>
      </div>
    </div>
  );
}
