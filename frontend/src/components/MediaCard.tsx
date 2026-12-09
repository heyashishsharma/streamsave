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
      classes: "border-red-800/70 bg-red-950/60 text-red-200",
    };
  }
  if (platform === "instagram") {
    return {
      text: "Instagram",
      classes: "border-fuchsia-800/70 bg-fuchsia-950/60 text-fuchsia-200",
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
    <section className="space-y-5 rounded-2xl border border-zinc-800 bg-zinc-950 p-5 shadow-xl">
      <div className="flex flex-col gap-4 sm:flex-row">
        {info.thumbnail && (
          <div className="relative aspect-video w-full shrink-0 overflow-hidden rounded-xl bg-zinc-900 sm:w-52">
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
                className="absolute inset-0 flex items-center justify-center bg-black/65 px-3 text-center text-xs font-medium text-white hover:bg-black/50"
              >
                18+ Preview — Click to reveal
              </button>
            )}
            {durationText && (
              <span className="absolute right-2 bottom-2 rounded bg-black/80 px-1.5 py-0.5 font-mono text-[11px] text-zinc-100">
                {durationText}
              </span>
            )}
          </div>
        )}

        <div className="min-w-0 flex-1 space-y-2">
          <div className="flex flex-wrap items-center gap-2">
            <span className={`rounded-md border px-2 py-0.5 text-xs font-medium ${badge.classes}`}>
              {badge.text}
            </span>
            {isAdult && (
              <span className="rounded-md border border-amber-800 bg-amber-950/70 px-2 py-0.5 text-xs font-medium text-amber-300">
                18+
              </span>
            )}
          </div>
          <h2 className="line-clamp-2 text-base font-semibold text-zinc-100">{info.title}</h2>
          {info.uploader && <p className="text-xs text-zinc-400">{info.uploader}</p>}
        </div>
      </div>

      <div className="grid grid-cols-2 gap-1.5 rounded-xl bg-zinc-900 p-1">
        <button
          type="button"
          disabled={isBusy}
          onClick={() => onSwitchMode("video")}
          className={`rounded-lg py-2 text-sm font-medium transition ${
            mode === "video"
              ? "bg-white text-black shadow-sm"
              : "text-zinc-400 hover:text-white"
          } disabled:opacity-60`}
        >
          Video (MP4)
        </button>
        <button
          type="button"
          disabled={isBusy}
          onClick={() => onSwitchMode("audio")}
          className={`rounded-lg py-2 text-sm font-medium transition ${
            mode === "audio"
              ? "bg-white text-black shadow-sm"
              : "text-zinc-400 hover:text-white"
          } disabled:opacity-60`}
        >
          Audio (MP3 / M4A)
        </button>
      </div>

      <div className="space-y-2">
        <label htmlFor="quality-select" className="block text-xs font-medium text-zinc-400">
          Select {mode === "video" ? "Resolution" : "Audio Bitrate / Format"}
        </label>
        <select
          id="quality-select"
          value={selectedQuality}
          disabled={isBusy}
          onChange={(e) => onSelectQuality(e.target.value)}
          className="w-full rounded-xl border border-zinc-800 bg-zinc-900 px-3.5 py-2.5 text-sm text-zinc-100 focus:border-zinc-500 focus:outline-none disabled:opacity-60"
        >
          {activeOptions.map((opt) => (
            <option key={opt.id} value={opt.id}>
              {opt.label}
            </option>
          ))}
        </select>
      </div>

      <button
        type="button"
        onClick={onStartDownload}
        disabled={isBusy}
        className="w-full rounded-xl bg-white py-3 text-sm font-semibold text-black transition hover:bg-zinc-200 disabled:cursor-not-allowed disabled:opacity-50"
      >
        {isBusy
          ? job?.stage === "merging"
            ? "Processing with FFmpeg..."
            : `Downloading... ${job?.progress ?? 0}%`
          : `Download ${mode === "video" ? "Video (MP4)" : "Audio"}`}
      </button>

      {job && job.stage !== "error" && (
        <div className="space-y-2">
          <div className="h-2 w-full overflow-hidden rounded-full bg-zinc-800">
            <div
              className="h-full bg-white transition-all duration-300"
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
    </section>
  );
}
