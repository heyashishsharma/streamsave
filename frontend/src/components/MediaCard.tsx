"use client";

import type { JobState, MediaInfo } from "@/types/media";

type MediaCardProps = {
  apiBase: string;
  info: MediaInfo;
  mode: "video" | "audio";
  selectedQuality: string;
  revealThumb: boolean;
  job: JobState | null;
  isBusy: boolean;
  onRevealThumb: () => void;
  onSwitchMode: (next: "video" | "audio") => void;
  onSelectQuality: (quality: string) => void;
  onStartDownload: () => void;
};

function formatDuration(seconds: number | null): string {
  if (!seconds || seconds <= 0) return "";
  const h = Math.floor(seconds / 3600);
  const m = Math.floor((seconds % 3600) / 60);
  const s = Math.floor(seconds % 60);
  return h > 0
    ? `${h}:${String(m).padStart(2, "0")}:${String(s).padStart(2, "0")}`
    : `${m}:${String(s).padStart(2, "0")}`;
}

function platformLabel(platform: MediaInfo["platform"]): { text: string; classes: string } {
  if (platform === "youtube") {
    return {
      text: "YouTube Priority",
      classes:
        "border-red-300 bg-red-50 text-red-700 dark:border-red-700/70 dark:bg-red-950/70 dark:text-red-200",
    };
  }
  if (platform === "instagram") {
    return {
      text: "Instagram",
      classes:
        "border-fuchsia-300 bg-fuchsia-50 text-fuchsia-700 dark:border-fuchsia-700/70 dark:bg-fuchsia-950/70 dark:text-fuchsia-200",
    };
  }
  return {
    text: "External / Generic",
    classes:
      "border-zinc-300 bg-zinc-100 text-zinc-700 dark:border-zinc-700 dark:bg-zinc-800/80 dark:text-zinc-200",
  };
}

export function MediaCard({
  apiBase,
  info,
  mode,
  selectedQuality,
  revealThumb,
  job,
  isBusy,
  onRevealThumb,
  onSwitchMode,
  onSelectQuality,
  onStartDownload,
}: MediaCardProps) {
  const activeOptions = mode === "video" ? info.video_options : info.audio_options;
  const isAdult = info.age_limit >= 18;
  const badge = platformLabel(info.platform);
  const durationText = formatDuration(info.duration);

  return (
    <section className="space-y-5 rounded-lg border border-zinc-200 bg-white/95 p-5 shadow-lg backdrop-blur-md sm:p-6 dark:border-zinc-800/90 dark:bg-[#0d0d11]/95 dark:shadow-[0_24px_64px_rgba(0,0,0,0.65)]">
      <div className="flex flex-col gap-4 border-b border-zinc-200 pb-5 sm:flex-row sm:items-center dark:border-zinc-800/80">
        {info.thumbnail && (
          <div className="relative aspect-video w-full shrink-0 overflow-hidden rounded-md border border-zinc-200 bg-zinc-100 sm:w-56 dark:border-zinc-800 dark:bg-zinc-900">
            {/* eslint-disable-next-line @next/next/no-img-element */}
            <img
              src={`${apiBase}/api/thumbnail?url=${encodeURIComponent(info.thumbnail)}`}
              alt={info.title}
              className={`h-full w-full object-cover transition duration-300 ${
                isAdult && !revealThumb ? "scale-110 blur-xl" : ""
              }`}
            />
            {isAdult && !revealThumb && (
              <button
                type="button"
                onClick={onRevealThumb}
                className="font-saint-condensed absolute inset-0 flex cursor-pointer items-center justify-center bg-black/70 px-3 text-center text-xs tracking-wider text-white uppercase transition hover:bg-black/55"
              >
                18+ Preview — Click to Reveal
              </button>
            )}
            {durationText && (
              <span className="font-saint-condensed absolute right-2 bottom-2 rounded border border-white/10 bg-black/85 px-2 py-0.5 text-xs tracking-wider text-zinc-100">
                {durationText}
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
            {isAdult && (
              <span className="font-saint-condensed rounded border border-amber-300 bg-amber-50 px-2.5 py-0.5 text-xs tracking-wider text-amber-800 uppercase dark:border-amber-700/70 dark:bg-amber-950/70 dark:text-amber-300">
                18+ Restricted
              </span>
            )}
          </div>
          <h2 className="font-saint line-clamp-2 text-lg leading-snug tracking-tight text-zinc-900 dark:text-white">
            {info.title}
          </h2>
          {info.uploader && (
            <p className="font-saint-condensed text-xs tracking-wider text-zinc-500 uppercase dark:text-zinc-400">
              Channel // {info.uploader}
            </p>
          )}
        </div>
      </div>

      <div className="space-y-4">
        <div className="grid grid-cols-2 gap-1.5 rounded-lg border border-zinc-200 bg-zinc-100 p-1.5 dark:border-zinc-800/80 dark:bg-[#070709]">
          <button
            type="button"
            disabled={isBusy}
            onClick={() => onSwitchMode("video")}
            className={`font-saint inline-flex cursor-pointer items-center justify-center rounded-md py-2.5 pt-[11px] pb-[9px] text-sm leading-none tracking-wide transition ${
              mode === "video"
                ? "bg-zinc-900 text-white shadow-sm dark:bg-white dark:text-black"
                : "text-zinc-600 hover:bg-zinc-200/70 hover:text-zinc-900 dark:text-zinc-400 dark:hover:bg-zinc-900 dark:hover:text-white"
            } disabled:cursor-not-allowed disabled:opacity-60`}
          >
            Video (MP4)
          </button>
          <button
            type="button"
            disabled={isBusy}
            onClick={() => onSwitchMode("audio")}
            className={`font-saint inline-flex cursor-pointer items-center justify-center rounded-md py-2.5 pt-[11px] pb-[9px] text-sm leading-none tracking-wide transition ${
              mode === "audio"
                ? "bg-zinc-900 text-white shadow-sm dark:bg-white dark:text-black"
                : "text-zinc-600 hover:bg-zinc-200/70 hover:text-zinc-900 dark:text-zinc-400 dark:hover:bg-zinc-900 dark:hover:text-white"
            } disabled:cursor-not-allowed disabled:opacity-60`}
          >
            Audio (MP3 / M4A)
          </button>
        </div>

        <div className="space-y-2">
          <label
            htmlFor="quality-select"
            className="font-saint-condensed block text-xs tracking-widest text-zinc-600 uppercase dark:text-zinc-400"
          >
            Select {mode === "video" ? "Resolution" : "Audio Bitrate / Format"}
          </label>
          <div className="relative">
            <select
              id="quality-select"
              value={selectedQuality}
              disabled={isBusy}
              onChange={(e) => onSelectQuality(e.target.value)}
              className="font-saint w-full appearance-none rounded-md border border-zinc-300 bg-zinc-50 px-4 py-3 pr-10 text-sm tracking-wide text-zinc-900 transition focus:border-zinc-500 focus:outline-none disabled:cursor-not-allowed disabled:opacity-60 dark:border-zinc-800 dark:bg-[#070709] dark:text-zinc-100"
            >
              {activeOptions.map((opt) => (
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
            ? job?.stage === "merging"
              ? "Processing with FFmpeg..."
              : `Downloading ${job?.progress ?? 0}%`
            : `Download ${mode === "video" ? "Video (MP4)" : "Audio"}`}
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
                  href={`${apiBase}/api/jobs/${job.job_id}/file`}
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
