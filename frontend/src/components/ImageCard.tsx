"use client";

import type { ImageInfo, ImageJobState } from "@/types/image";

type ImageCardProps = {
  apiBase: string;
  info: ImageInfo;
  scope: "single" | "all";
  selectedIndex: number;
  selectedFormat: string;
  revealAdult: boolean;
  job: ImageJobState | null;
  isBusy: boolean;
  onRevealAdult: () => void;
  onSwitchScope: (next: "single" | "all") => void;
  onSelectIndex: (index: number) => void;
  onSelectFormat: (formatId: string) => void;
  onStartDownload: () => void;
};

function sourceBadge(platform: string): { text: string; classes: string } {
  const key = platform.toLowerCase();
  if (key === "youtube") {
    return {
      text: "YouTube Thumbnail",
      classes:
        "border-red-300 bg-red-50 text-red-700 dark:border-red-700/70 dark:bg-red-950/70 dark:text-red-200",
    };
  }
  if (key === "instagram") {
    return {
      text: "Instagram",
      classes:
        "border-fuchsia-300 bg-fuchsia-50 text-fuchsia-700 dark:border-fuchsia-700/70 dark:bg-fuchsia-950/70 dark:text-fuchsia-200",
    };
  }
  if (key === "direct") {
    return {
      text: "Direct Image",
      classes:
        "border-emerald-300 bg-emerald-50 text-emerald-700 dark:border-emerald-700/70 dark:bg-emerald-950/70 dark:text-emerald-200",
    };
  }
  return {
    text: platform.toUpperCase(),
    classes:
      "border-zinc-300 bg-zinc-100 text-zinc-700 dark:border-zinc-700 dark:bg-zinc-800/80 dark:text-zinc-200",
  };
}

export function ImageCard({
  apiBase,
  info,
  scope,
  selectedIndex,
  selectedFormat,
  revealAdult,
  job,
  isBusy,
  onRevealAdult,
  onSwitchScope,
  onSelectIndex,
  onSelectFormat,
  onStartDownload,
}: ImageCardProps) {
  const activeImage = info.images[selectedIndex] || info.images[0];
  const hasMultiple = info.images.length > 1;
  const isAdult = info.age_limit >= 18;
  const badge = sourceBadge(info.platform);
  const dimChip =
    activeImage?.width && activeImage?.height
      ? `${activeImage.width}x${activeImage.height} ${activeImage.ext.toUpperCase()}`
      : activeImage?.ext.toUpperCase();

  return (
    <section className="space-y-5 rounded-lg border border-zinc-200 bg-white/95 p-5 shadow-lg backdrop-blur-md sm:p-6 dark:border-zinc-800/90 dark:bg-[#0d0d11]/95 dark:shadow-[0_24px_64px_rgba(0,0,0,0.65)]">
      <div className="flex flex-col gap-4 border-b border-zinc-200 pb-5 sm:flex-row sm:items-center dark:border-zinc-800/80">
        {activeImage && (
          <div className="relative aspect-video w-full shrink-0 overflow-hidden rounded-md border border-zinc-200 bg-zinc-100 sm:w-56 dark:border-zinc-800 dark:bg-zinc-900">
            {/* eslint-disable-next-line @next/next/no-img-element */}
            <img
              src={`${apiBase}/api/image/preview?url=${encodeURIComponent(activeImage.url)}`}
              alt={info.title}
              className={`h-full w-full object-cover transition duration-300 ${
                isAdult && !revealAdult ? "scale-110 blur-xl" : ""
              }`}
            />
            {isAdult && !revealAdult && (
              <button
                type="button"
                onClick={onRevealAdult}
                className="font-saint-condensed absolute inset-0 flex cursor-pointer items-center justify-center bg-black/70 px-3 text-center text-xs tracking-wider text-white uppercase transition hover:bg-black/55"
              >
                18+ Preview — Click to Reveal
              </button>
            )}
            {dimChip && (
              <span className="font-saint-condensed absolute right-2 bottom-2 rounded border border-white/10 bg-black/85 px-2 py-0.5 text-xs tracking-wider text-zinc-100">
                {dimChip}
              </span>
            )}
          </div>
        )}

        <div className="min-w-0 flex-1 space-y-2.5">
          <div className="flex flex-wrap items-center gap-2">
            <span
              className={`font-saint-condensed rounded border px-2.5 py-0.5 text-xs tracking-wider uppercase ${badge.classes}`}
            >
              {badge.text}
            </span>
            {hasMultiple && (
              <span className="font-saint-condensed rounded border border-zinc-300 bg-zinc-100 px-2.5 py-0.5 text-xs tracking-wider text-zinc-700 uppercase dark:border-zinc-700 dark:bg-zinc-900 dark:text-zinc-200">
                {info.images.length} Images
              </span>
            )}
            {isAdult && (
              <span className="font-saint-condensed rounded border border-amber-300 bg-amber-50 px-2.5 py-0.5 text-xs tracking-wider text-amber-800 uppercase dark:border-amber-700/70 dark:bg-amber-950/70 dark:text-amber-300">
                18+ Restricted
              </span>
            )}
          </div>
          <h2 className="font-saint line-clamp-2 text-lg leading-snug tracking-tight text-zinc-900 dark:text-white">
            {info.title}
          </h2>
          {info.author && (
            <p className="font-saint-condensed text-xs tracking-wider text-zinc-500 uppercase dark:text-zinc-400">
              Source // {info.author}
            </p>
          )}
        </div>
      </div>

      <div className="space-y-4">
        {hasMultiple && (
          <div className="grid grid-cols-2 gap-1.5 rounded-lg border border-zinc-200 bg-zinc-100 p-1.5 dark:border-zinc-800/80 dark:bg-[#070709]">
            <button
              type="button"
              disabled={isBusy}
              onClick={() => onSwitchScope("single")}
              className={`font-saint inline-flex cursor-pointer items-center justify-center rounded-md py-2.5 pt-[11px] pb-[9px] text-sm leading-none tracking-wide transition ${
                scope === "single"
                  ? "bg-zinc-900 text-white shadow-sm dark:bg-white dark:text-black"
                  : "text-zinc-600 hover:bg-zinc-200/70 hover:text-zinc-900 dark:text-zinc-400 dark:hover:bg-zinc-900 dark:hover:text-white"
              } disabled:cursor-not-allowed disabled:opacity-60`}
            >
              Single Image
            </button>
            <button
              type="button"
              disabled={isBusy}
              onClick={() => onSwitchScope("all")}
              className={`font-saint inline-flex cursor-pointer items-center justify-center rounded-md py-2.5 pt-[11px] pb-[9px] text-sm leading-none tracking-wide transition ${
                scope === "all"
                  ? "bg-zinc-900 text-white shadow-sm dark:bg-white dark:text-black"
                  : "text-zinc-600 hover:bg-zinc-200/70 hover:text-zinc-900 dark:text-zinc-400 dark:hover:bg-zinc-900 dark:hover:text-white"
              } disabled:cursor-not-allowed disabled:opacity-60`}
            >
              All ({info.images.length} ZIP)
            </button>
          </div>
        )}

        {hasMultiple && scope === "single" && (
          <div className="space-y-2">
            <span className="font-saint-condensed block text-xs tracking-widest text-zinc-600 uppercase dark:text-zinc-400">
              Pick Image ({selectedIndex + 1} of {info.images.length})
            </span>
            <div className="flex gap-2 overflow-x-auto pb-1">
              {info.images.map((item) => (
                <button
                  key={item.index}
                  type="button"
                  disabled={isBusy}
                  onClick={() => onSelectIndex(item.index)}
                  className={`relative h-14 w-20 shrink-0 cursor-pointer overflow-hidden rounded-lg border transition ${
                    selectedIndex === item.index
                      ? "border-zinc-900 ring-2 ring-zinc-900/30 dark:border-white dark:ring-white/40"
                      : "border-zinc-300 opacity-75 hover:opacity-100 dark:border-zinc-800 dark:opacity-70"
                  }`}
                >
                  {/* eslint-disable-next-line @next/next/no-img-element */}
                  <img
                    src={`${apiBase}/api/image/preview?url=${encodeURIComponent(item.url)}`}
                    alt={item.label}
                    className={`h-full w-full object-cover ${
                      isAdult && !revealAdult ? "blur-md" : ""
                    }`}
                  />
                </button>
              ))}
            </div>
          </div>
        )}

        <div className="space-y-2">
          <label
            htmlFor="image-format-select"
            className="font-saint-condensed block text-xs tracking-widest text-zinc-600 uppercase dark:text-zinc-400"
          >
            Select Output Format
          </label>
          <div className="relative">
            <select
              id="image-format-select"
              value={selectedFormat}
              disabled={isBusy}
              onChange={(e) => onSelectFormat(e.target.value)}
              className="font-saint w-full appearance-none rounded-md border border-zinc-300 bg-zinc-50 px-4 py-3 pr-10 text-sm tracking-wide text-zinc-900 transition focus:border-zinc-500 focus:outline-none disabled:cursor-not-allowed disabled:opacity-60 dark:border-zinc-800 dark:bg-[#070709] dark:text-zinc-100"
            >
              {info.format_options.map((opt) => (
                <option
                  key={opt.id}
                  value={opt.id}
                  className="bg-white text-zinc-900 dark:bg-[#0d0d11] dark:text-zinc-100"
                >
                  {opt.label}
                </option>
              ))}
            </select>
            <svg
              aria-hidden="true"
              viewBox="0 0 20 20"
              fill="currentColor"
              className="pointer-events-none absolute top-1/2 right-3.5 h-4 w-4 -translate-y-1/2 text-zinc-500 dark:text-zinc-400"
            >
              <path
                fillRule="evenodd"
                d="M5.23 7.21a.75.75 0 011.06.02L10 11.168l3.71-3.938a.75.75 0 111.08 1.04l-4.25 4.5a.75.75 0 01-1.08 0l-4.25-4.5a.75.75 0 01.02-1.06z"
                clipRule="evenodd"
              />
            </svg>
          </div>
        </div>

        <button
          type="button"
          onClick={onStartDownload}
          disabled={isBusy}
          className="font-saint-expanded inline-flex w-full cursor-pointer items-center justify-center gap-2 rounded-md bg-zinc-900 py-3.5 pt-[15px] pb-[13px] pl-[0.04em] text-sm leading-none tracking-wider text-white uppercase shadow-md transition hover:bg-zinc-800 disabled:cursor-not-allowed disabled:opacity-50 dark:bg-white dark:text-black dark:shadow-[0_0_24px_rgba(255,255,255,0.12)] dark:hover:bg-zinc-200"
        >
          {isBusy
            ? job?.stage === "converting"
              ? "Converting Image..."
              : `Downloading ${job?.progress ?? 0}%`
            : scope === "all" && hasMultiple
              ? `Download All (${info.images.length} Images ZIP)`
              : "Download Image"}
        </button>

        {job && job.stage !== "error" && (
          <div className="space-y-2.5 rounded-md border border-zinc-200 bg-zinc-50 p-3.5 dark:border-zinc-800/80 dark:bg-[#070709]">
            <div className="flex items-center justify-between text-xs">
              <span className="font-saint-condensed tracking-wider text-zinc-600 uppercase dark:text-zinc-400">
                Stage // {job.stage}
              </span>
              <span className="font-mono text-zinc-800 dark:text-zinc-200">{job.progress}%</span>
            </div>
            <div className="h-2 w-full overflow-hidden rounded-full bg-zinc-200 dark:bg-zinc-800">
              <div
                className={`h-full transition-all duration-300 ${
                  job.stage === "ready" ? "bg-emerald-500 dark:bg-emerald-400" : "bg-red-500"
                }`}
                style={{ width: `${job.progress}%` }}
              />
            </div>
            {job.stage === "ready" && (
              <p className="text-xs text-emerald-700 dark:text-emerald-400">
                Ready! If your browser blocked the automatic save prompt,{" "}
                <a
                  href={`${apiBase}/api/image/jobs/${job.job_id}/file`}
                  className="font-medium underline hover:text-emerald-600 dark:hover:text-emerald-300"
                >
                  click here to save {job.filename}
                </a>
                .
              </p>
            )}
          </div>
        )}
      </div>
    </section>
  );
}
