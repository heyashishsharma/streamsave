"use client";

import { useState } from "react";
import type { ScrubberInspectResponse, ScrubberJobStatus } from "@/types/scrubber";

type ScrubberCardProps = {
  inspect: ScrubberInspectResponse;
  localPreviewUrl: string | null;
  selectedFormat: string;
  job: ScrubberJobStatus | null;
  isBusy: boolean;
  onSelectFormat: (formatId: string) => void;
  onStartScrub: () => void;
  onReset: () => void;
};

function formatFileSize(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(2)} MB`;
}

function formatDuration(seconds: number | null): string | null {
  if (seconds === null || !Number.isFinite(seconds)) return null;
  const total = Math.max(0, Math.round(seconds));
  const hrs = Math.floor(total / 3600);
  const mins = Math.floor((total % 3600) / 60);
  const secs = total % 60;
  if (hrs > 0) {
    return `${hrs}:${String(mins).padStart(2, "0")}:${String(secs).padStart(2, "0")}`;
  }
  return `${mins}:${String(secs).padStart(2, "0")}`;
}

function kindBadge(kind: ScrubberInspectResponse["media_kind"]): {
  text: string;
  classes: string;
} {
  if (kind === "video") {
    return {
      text: "Video Container",
      classes:
        "border-red-300 bg-red-50 text-red-700 dark:border-red-700/70 dark:bg-red-950/70 dark:text-red-200",
    };
  }
  if (kind === "gif") {
    return {
      text: "Animated GIF",
      classes:
        "border-fuchsia-300 bg-fuchsia-50 text-fuchsia-700 dark:border-fuchsia-700/70 dark:bg-fuchsia-950/70 dark:text-fuchsia-200",
    };
  }
  return {
    text: "Image File",
    classes:
      "border-emerald-300 bg-emerald-50 text-emerald-700 dark:border-emerald-700/70 dark:bg-emerald-950/70 dark:text-emerald-200",
  };
}

export function ScrubberCard({
  inspect,
  localPreviewUrl,
  selectedFormat,
  job,
  isBusy,
  onSelectFormat,
  onStartScrub,
  onReset,
}: ScrubberCardProps) {
  const [showAllTags, setShowAllTags] = useState(true);
  const badge = kindBadge(inspect.media_kind);
  const durationLabel = formatDuration(inspect.duration);
  const dimChip =
    inspect.width && inspect.height
      ? `${inspect.width}x${inspect.height} ${inspect.source_ext.replace(".", "").toUpperCase()}`
      : inspect.source_ext.replace(".", "").toUpperCase();

  return (
    <section className="space-y-5 rounded-lg border border-zinc-200 bg-white/95 p-5 shadow-lg backdrop-blur-md sm:p-6 dark:border-zinc-800/90 dark:bg-[#0d0d11]/95 dark:shadow-[0_24px_64px_rgba(0,0,0,0.65)]">
      <div className="flex flex-col gap-4 border-b border-zinc-200 pb-5 sm:flex-row sm:items-center dark:border-zinc-800/80">
        <div className="relative aspect-video w-full shrink-0 overflow-hidden rounded-md border border-zinc-200 bg-zinc-100 sm:w-56 dark:border-zinc-800 dark:bg-zinc-900">
          {inspect.media_kind === "video" ? (
            localPreviewUrl ? (
              <video
                src={localPreviewUrl}
                muted
                playsInline
                controls
                className="h-full w-full object-cover"
              />
            ) : (
              <div className="flex h-full w-full flex-col items-center justify-center gap-1.5 text-zinc-500 dark:text-zinc-400">
                <svg
                  aria-hidden="true"
                  viewBox="0 0 24 24"
                  fill="none"
                  stroke="currentColor"
                  strokeWidth="1.6"
                  className="h-8 w-8"
                >
                  <rect x="3" y="5" width="18" height="14" rx="2" />
                  <path d="m10 9 5 3-5 3V9z" fill="currentColor" stroke="none" />
                </svg>
                <span className="font-saint-condensed text-xs tracking-wider uppercase">
                  Video Uploaded
                </span>
              </div>
            )
          ) : localPreviewUrl ? (
            /* eslint-disable-next-line @next/next/no-img-element */
            <img
              src={localPreviewUrl}
              alt={inspect.filename}
              className="h-full w-full object-cover"
            />
          ) : (
            <div className="flex h-full w-full items-center justify-center text-xs text-zinc-500 dark:text-zinc-400">
              Preview unavailable
            </div>
          )}

          {durationLabel && (
            <span className="font-saint-condensed absolute bottom-2 left-2 rounded border border-white/10 bg-black/85 px-2 py-0.5 text-xs tracking-wider text-zinc-100">
              {durationLabel}
            </span>
          )}
          {dimChip && (
            <span className="font-saint-condensed absolute right-2 bottom-2 rounded border border-white/10 bg-black/85 px-2 py-0.5 text-xs tracking-wider text-zinc-100">
              {dimChip}
            </span>
          )}
        </div>

        <div className="min-w-0 flex-1 space-y-2.5">
          <div className="flex flex-wrap items-center gap-2">
            <span
              className={`font-saint-condensed rounded border px-2.5 py-0.5 text-xs tracking-wider uppercase ${badge.classes}`}
            >
              {badge.text}
            </span>
            <span
              className={`font-saint-condensed rounded border px-2.5 py-0.5 text-xs tracking-wider uppercase ${
                inspect.metadata_count > 0
                  ? "border-amber-300 bg-amber-50 text-amber-800 dark:border-amber-700/70 dark:bg-amber-950/70 dark:text-amber-300"
                  : "border-emerald-300 bg-emerald-50 text-emerald-700 dark:border-emerald-700/70 dark:bg-emerald-950/70 dark:text-emerald-200"
              }`}
            >
              {inspect.metadata_count}{" "}
              {inspect.metadata_count === 1 ? "Metadata Tag" : "Metadata Tags"}
            </span>
          </div>
          <h2 className="font-saint line-clamp-2 text-lg leading-snug tracking-tight text-zinc-900 dark:text-white">
            {inspect.filename}
          </h2>
          <p className="font-saint-condensed text-xs tracking-wider text-zinc-500 uppercase dark:text-zinc-400">
            Size // {formatFileSize(inspect.size_bytes)}
            {inspect.width && inspect.height
              ? ` • ${inspect.width}x${inspect.height}`
              : ""}
          </p>
        </div>
      </div>

      {/* Detected Metadata Inspector */}
      <div className="space-y-2.5 rounded-md border border-zinc-200 bg-zinc-50 p-3.5 dark:border-zinc-800/80 dark:bg-[#070709]">
        <div className="flex items-center justify-between gap-2">
          <span className="font-saint-condensed text-xs tracking-widest text-zinc-600 uppercase dark:text-zinc-400">
            Detected Metadata ({inspect.metadata_count})
          </span>
          {inspect.metadata_tags.length > 0 && (
            <button
              type="button"
              onClick={() => setShowAllTags((prev) => !prev)}
              className="font-saint-condensed cursor-pointer text-xs tracking-wider text-zinc-700 uppercase underline hover:text-zinc-900 dark:text-zinc-300 dark:hover:text-white"
            >
              {showAllTags ? "Hide Tags" : "Show Tags"}
            </button>
          )}
        </div>

        {inspect.metadata_tags.length === 0 ? (
          <p className="text-xs leading-relaxed text-zinc-500 dark:text-zinc-400">
            No embedded EXIF, XMP, or container tags were found. Running clean
            re-export still guarantees sanitized headers and format conversion.
          </p>
        ) : showAllTags ? (
          <div className="max-h-48 space-y-1.5 overflow-y-auto pr-1">
            {inspect.metadata_tags.map((tag, idx) => (
              <div
                key={`${tag.key}-${idx}`}
                className="flex flex-col gap-0.5 rounded border border-zinc-200/80 bg-white px-2.5 py-1.5 text-xs sm:flex-row sm:items-baseline sm:justify-between sm:gap-4 dark:border-zinc-800/80 dark:bg-zinc-900/60"
              >
                <span className="font-mono text-[11px] font-medium text-zinc-700 dark:text-zinc-300">
                  {tag.key}
                </span>
                <span className="truncate font-mono text-[11px] text-zinc-500 dark:text-zinc-400">
                  {tag.value}
                </span>
              </div>
            ))}
          </div>
        ) : null}
      </div>

      {/* Output Format Selector */}
      <div className="space-y-4">
        <div className="space-y-2">
          <label
            htmlFor="scrubber-format-select"
            className="font-saint-condensed block text-xs tracking-widest text-zinc-600 uppercase dark:text-zinc-400"
          >
            Select Clean Output Format
          </label>
          <div className="relative">
            <select
              id="scrubber-format-select"
              value={selectedFormat}
              disabled={isBusy}
              onChange={(e) => onSelectFormat(e.target.value)}
              className="font-saint w-full appearance-none rounded-md border border-zinc-300 bg-zinc-50 px-4 py-3 pr-10 text-sm tracking-wide text-zinc-900 transition focus:border-zinc-500 focus:outline-none disabled:cursor-not-allowed disabled:opacity-60 dark:border-zinc-800 dark:bg-[#070709] dark:text-zinc-100"
            >
              {inspect.format_options.map((opt) => (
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

        <div className="flex flex-col gap-2 sm:flex-row">
          <button
            type="button"
            onClick={onStartScrub}
            disabled={isBusy}
            className="font-saint-expanded inline-flex flex-1 cursor-pointer items-center justify-center gap-2 rounded-md bg-zinc-900 py-3.5 pt-[15px] pb-[13px] pl-[0.04em] text-sm leading-none tracking-wider text-white uppercase shadow-md transition hover:bg-zinc-800 disabled:cursor-not-allowed disabled:opacity-50 dark:bg-white dark:text-black dark:shadow-[0_0_24px_rgba(255,255,255,0.12)] dark:hover:bg-zinc-200"
          >
            {isBusy
              ? job?.stage === "verifying"
                ? "Verifying Output..."
                : `Cleaning ${Math.round(job?.progress ?? 0)}%`
              : "Strip Metadata & Download"}
          </button>

          <button
            type="button"
            onClick={onReset}
            disabled={isBusy}
            className="font-saint-condensed inline-flex cursor-pointer items-center justify-center rounded-md border border-zinc-300 bg-zinc-100 px-5 py-3 pt-[13px] pb-[11px] text-xs leading-none tracking-widest text-zinc-700 uppercase transition hover:bg-zinc-200 hover:text-zinc-900 disabled:cursor-not-allowed disabled:opacity-50 dark:border-zinc-700 dark:bg-zinc-900 dark:text-zinc-300 dark:hover:bg-zinc-800 dark:hover:text-white"
          >
            New File
          </button>
        </div>

        {job && job.stage !== "error" && job.stage !== "inspected" && (
          <div className="space-y-2.5 rounded-md border border-zinc-200 bg-zinc-50 p-3.5 dark:border-zinc-800/80 dark:bg-[#070709]">
            <div className="flex items-center justify-between text-xs">
              <span className="font-saint-condensed tracking-wider text-zinc-600 uppercase dark:text-zinc-400">
                Stage // {job.stage}
              </span>
              <span className="font-mono text-zinc-800 dark:text-zinc-200">
                {Math.round(job.progress)}%
              </span>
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
              <p className="text-xs leading-relaxed text-emerald-700 dark:text-emerald-400">
                Clean file verified ({job.remaining_metadata_count ?? 0} remaining
                metadata tags) and download triggered for{" "}
                <span className="font-mono font-medium">{job.filename}</span>. Temporary
                upload files are automatically cleared from the server after transfer.
              </p>
            )}
          </div>
        )}
      </div>
    </section>
  );
}
