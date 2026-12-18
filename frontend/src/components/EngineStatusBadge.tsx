"use client";

type EngineStatusBadgeProps = {
  offline: boolean;
  ready: boolean;
  readyLabel?: string;
};

export function EngineStatusBadge({
  offline,
  ready,
  readyLabel = "Engine Ready",
}: EngineStatusBadgeProps) {
  return (
    <div className="flex justify-center">
      <div className="inline-flex items-center gap-2.5 rounded-full border border-zinc-200 bg-white/95 px-4 py-1.5 shadow-sm backdrop-blur-sm dark:border-zinc-800/80 dark:bg-[#0d0d11]/90">
        <span className="relative flex h-2.5 w-2.5" aria-hidden="true">
          {!offline && ready && (
            <span className="absolute inline-flex h-full w-full animate-ping rounded-full bg-emerald-400 opacity-75" />
          )}
          <span
            className={`relative inline-flex h-2.5 w-2.5 rounded-full ${
              offline
                ? "bg-red-500"
                : ready
                  ? "animate-pulse bg-emerald-500 shadow-[0_0_8px_rgba(16,185,129,0.8)] dark:bg-emerald-400"
                  : "animate-pulse bg-zinc-400 dark:bg-zinc-500"
            }`}
          />
        </span>
        <span className="font-saint-condensed text-xs tracking-wider text-zinc-700 uppercase dark:text-zinc-200">
          {offline ? "API Offline" : ready ? readyLabel : "Connecting..."}
        </span>
      </div>
    </div>
  );
}
