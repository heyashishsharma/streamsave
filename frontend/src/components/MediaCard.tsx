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
      classes: "border-red-700/70 bg-red-950/70 text-red-200",
    };
  }
  if (platform === "instagram") {
    return {
      text: "Instagram",
      classes: "border-fuchsia-700/70 bg-fuchsia-950/70 text-fuchsia-200",
    };
  }
  return {
    text: "External / Generic",
    classes: "border-zinc-700 bg-zinc-800/80 text-zinc-200",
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
    <section className="space-y-5 rounded-2xl border border-zinc-800/90 bg-[#0d0d11]/95 p-5 shadow-[0_24px_64px_rgba(0,0,0,0.65)] backdrop-blur-md sm:p-6">
      <div className="flex flex-col gap-4 border-b border-zinc-800/80 pb-5 sm:flex-row sm:items-center">
        {info.thumbnail && (
          <div className="relative aspect-video w-full shrink-0 overflow-hidden rounded-xl border border-zinc-800 bg-zinc-900 sm:w-56">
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
              <span className="font-saint-condensed rounded border border-amber-700/70 bg-amber-950/70 px-2.5 py-0.5 text-xs tracking-wider text-amber-300 uppercase">
                18+ Restricted
              </span>
            )}
          </div>
          <h2 className="font-saint line-clamp-2 text-lg leading-snug tracking-tight text-white">
            {info.title}
          </h2>
          {info.uploader && (
            <p className="font-saint-condensed text-xs tracking-wider text-zinc-400 uppercase">
              Channel // {info.uploader}
            </p>
          )}
        </div>
      </div>

      <div className="space-y-4">
        <div className="grid grid-cols-2 gap-1.5 rounded-xl border border-zinc-800/80 bg-[#070709] p-1.5">
          <button
            type="button"
            disabled={isBusy}
            onClick={() => onSwitchMode("video")}
            className={`font-saint cursor-pointer rounded-lg py-2.5 text-sm tracking-wide transition ${
              mode === "video"
                ? "bg-white text-black shadow-sm"
                : "text-zinc-400 hover:bg-zinc-900 hover:text-white"
            } disabled:cursor-not-allowed disabled:opacity-60`}
          >
            Video (MP4)
          </button>
          <button
            type="button"
            disabled={isBusy}
            onClick={() => onSwitchMode("audio")}
            className={`font-saint cursor-pointer rounded-lg py-2.5 text-sm tracking-wide transition ${
              mode === "audio"
                ? "bg-white text-black shadow-sm"
                : "text-zinc-400 hover:bg-zinc-900 hover:text-white"
            } disabled:cursor-not-allowed disabled:opacity-60`}
          >
            Audio (MP3 / M4A)
          </button>
        </div>

        <div className="space-y-2">
          <label
            htmlFor="quality-select"
            className="font-saint-condensed block text-xs tracking-widest text-zinc-400 uppercase"
          >
            Select {mode === "video" ? "Resolution" : "Audio Bitrate / Format"}
          </label>
          <div className="relative">
            <select
              id="quality-select"
              value={selectedQuality}
              disabled={isBusy}
              onChange={(e) => onSelectQuality(e.target.value)}
              className="font-saint w-full appearance-none rounded-xl border border-zinc-800 bg-[#070709] px-4 py-3 pr-10 text-sm tracking-wide text-zinc-100 transition focus:border-zinc-500 focus:outline-none disabled:cursor-not-allowed disabled:opacity-60"
            >
              {activeOptions.map((opt) => (
                <option key={opt.id} value={opt.id} className="bg-[#0d0d11] text-zinc-100">
                  {opt.label}
                </option>
              ))}
            </select>
            <svg
              aria-hidden="true"
              viewBox="0 0 20 20"
              fill="currentColor"
              className="pointer-events-none absolute top-1/2 right-3.5 h-4 w-4 -translate-y-1/2 text-zinc-400"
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
          className="font-saint-expanded flex w-full cursor-pointer items-center justify-center gap-2 rounded-xl bg-white py-3.5 text-sm tracking-wider text-black uppercase shadow-[0_0_24px_rgba(255,255,255,0.12)] transition hover:bg-zinc-200 disabled:cursor-not-allowed disabled:opacity-50"
        >
          {isBusy
            ? job?.stage === "merging"
              ? "Processing with FFmpeg..."
              : `Downloading ${job?.progress ?? 0}%`
            : `Download ${mode === "video" ? "Video (MP4)" : "Audio"}`}
        </button>

        {job && job.stage !== "error" && (
          <div className="space-y-2.5 rounded-xl border border-zinc-800/80 bg-[#070709] p-3.5">
            <div className="flex items-center justify-between text-xs">
              <span className="font-saint-condensed tracking-wider text-zinc-400 uppercase">
                Stage // {job.stage}
              </span>
              <span className="font-mono text-zinc-200">{job.progress}%</span>
            </div>
            <div className="h-2 w-full overflow-hidden rounded-full bg-zinc-800">
              <div
                className={`h-full transition-all duration-300 ${
                  job.stage === "ready" ? "bg-emerald-400" : "bg-red-500"
                }`}
                style={{ width: `${job.progress}%` }}
              />
            </div>
            {job.stage === "ready" && (
              <p className="text-xs text-emerald-400">
                Ready! If your browser blocked the automatic save prompt,{" "}
                <a
                  href={`${apiBase}/api/jobs/${job.job_id}/file`}
                  className="font-medium underline hover:text-emerald-300"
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
