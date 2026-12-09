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
      className="fixed inset-0 z-50 flex items-center justify-center bg-black/85 p-4 backdrop-blur-md"
    >
      <div className="w-full max-w-md space-y-5 rounded-2xl border border-zinc-800 bg-[#0d0d11] p-6 shadow-[0_24px_80px_rgba(0,0,0,0.85)]">
        <div className="space-y-2">
          <span className="font-saint-condensed inline-flex items-center gap-1.5 rounded border border-amber-700/60 bg-amber-950/60 px-2.5 py-0.5 text-xs tracking-wider text-amber-300 uppercase">
            18+ Content Gate
          </span>
          <h3
            id="age-gate-title"
            className="font-saint-expanded text-lg tracking-wide text-white uppercase"
          >
            Confirm Age &amp; Access
          </h3>
        </div>
        <p className="text-sm leading-relaxed text-zinc-400">
          This media is marked age-restricted or originates from an external 18+ source. Confirm
          that you are at least 18 years old and authorized to access and save this file locally.
        </p>
        <div className="flex justify-end gap-2.5 border-t border-zinc-800/80 pt-4">
          <button
            type="button"
            onClick={onCancel}
            className="font-saint cursor-pointer rounded-xl border border-zinc-700 bg-zinc-900 px-4 py-2 text-sm tracking-wide text-zinc-200 transition hover:bg-zinc-800"
          >
            Cancel
          </button>
          <button
            type="button"
            onClick={onConfirm}
            className="font-saint cursor-pointer rounded-xl bg-white px-5 py-2 text-sm tracking-wide text-black transition hover:bg-zinc-200"
          >
            I am 18+
          </button>
        </div>
      </div>
    </div>
  );
}
