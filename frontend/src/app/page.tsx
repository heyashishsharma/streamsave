"use client";

import { useEffect, useState } from "react";

import { AgeGateModal } from "@/components/AgeGateModal";
import { MediaCard } from "@/components/MediaCard";
import { ModeNav } from "@/components/ModeNav";
import type { JobState, MediaInfo, RuntimeHealth } from "@/types/media";

const API_BASE = process.env.NEXT_PUBLIC_API_URL || "http://127.0.0.1:8000";

function toFriendlyFetchError(err: unknown, fallback: string): string {
  if (err instanceof TypeError && /fetch|network/i.test(err.message)) {
    return `Cannot reach the backend API at ${API_BASE}. Make sure the FastAPI backend is running on port 8000.`;
  }
  return err instanceof Error ? err.message : fallback;
}

export default function DownloaderPage() {
  const [url, setUrl] = useState("");
  const [info, setInfo] = useState<MediaInfo | null>(null);
  const [mode, setMode] = useState<"video" | "audio">("video");
  const [selectedQuality, setSelectedQuality] = useState("");
  const [loadingInfo, setLoadingInfo] = useState(false);
  const [job, setJob] = useState<JobState | null>(null);
  const [showAgeModal, setShowAgeModal] = useState(false);
  const [revealThumb, setRevealThumb] = useState(false);
  const [error, setError] = useState("");
  const [health, setHealth] = useState<RuntimeHealth | null>(null);
  const [backendOffline, setBackendOffline] = useState(false);

  async function checkBackendHealth(): Promise<boolean> {
    try {
      const res = await fetch(`${API_BASE}/health`);
      if (!res.ok) throw new Error("Unhealthy");
      const data: RuntimeHealth = await res.json();
      setHealth(data);
      setBackendOffline(false);
      return true;
    } catch {
      setHealth(null);
      setBackendOffline(true);
      return false;
    }
  }

  useEffect(() => {
    let active = true;

    const poll = () => {
      fetch(`${API_BASE}/health`)
        .then((res) => (res.ok ? res.json() : Promise.reject(new Error("Unhealthy"))))
        .then((data: RuntimeHealth) => {
          if (active) {
            setHealth(data);
            setBackendOffline(false);
          }
        })
        .catch(() => {
          if (active) {
            setHealth(null);
            setBackendOffline(true);
          }
        });
    };

    poll();
    const intervalMs = backendOffline ? 2000 : 10000;
    const timer = setInterval(poll, intervalMs);
    return () => {
      active = false;
      clearInterval(timer);
    };
  }, [backendOffline]);

  useEffect(() => {
    if (!job || job.stage === "ready" || job.stage === "error") return;

    const timer = setInterval(async () => {
      try {
        const res = await fetch(`${API_BASE}/api/jobs/${job.job_id}`);
        const data: JobState = await res.json();
        if (!res.ok) throw new Error("Lost connection to download job.");

        setJob(data);
        if (data.stage === "ready") {
          clearInterval(timer);
          const anchor = document.createElement("a");
          anchor.href = `${API_BASE}/api/jobs/${data.job_id}/file`;
          anchor.download = data.filename || "";
          document.body.appendChild(anchor);
          anchor.click();
          anchor.remove();
        } else if (data.stage === "error") {
          clearInterval(timer);
          setError(data.error || "Download failed.");
        }
      } catch (err: unknown) {
        clearInterval(timer);
        setError(toFriendlyFetchError(err, "Status check failed."));
      }
    }, 1000);

    return () => clearInterval(timer);
  }, [job]);

  async function handleFetchInfo(e: React.FormEvent) {
    e.preventDefault();
    if (!url.trim()) return;

    setError("");
    setInfo(null);
    setJob(null);
    setRevealThumb(false);
    setLoadingInfo(true);

    try {
      const res = await fetch(`${API_BASE}/api/info`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ url }),
      });
      const data = await res.json();
      setBackendOffline(false);
      if (!res.ok) throw new Error(data.detail || "Failed to fetch media info.");

      setInfo(data);
      setMode("video");
      setSelectedQuality(data.video_options[0]?.id || "video_best");
    } catch (err: unknown) {
      if (err instanceof TypeError) setBackendOffline(true);
      setError(toFriendlyFetchError(err, "Could not extract media info."));
    } finally {
      setLoadingInfo(false);
    }
  }

  function switchMode(nextMode: "video" | "audio") {
    setMode(nextMode);
    if (!info) return;
    const list = nextMode === "video" ? info.video_options : info.audio_options;
    setSelectedQuality(list[0]?.id || "");
  }

  async function queueDownload() {
    if (!info) return;
    setError("");
    setJob(null);

    try {
      const res = await fetch(`${API_BASE}/api/jobs`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          url: info.normalized_url || url,
          mode,
          quality: selectedQuality,
        }),
      });
      const data = await res.json();
      if (!res.ok) throw new Error(data.detail || "Failed to start download.");

      setJob({
        job_id: data.job_id,
        stage: "queued",
        progress: 0,
        filename: null,
        error: null,
      });
    } catch (err: unknown) {
      if (err instanceof TypeError) setBackendOffline(true);
      setError(toFriendlyFetchError(err, "Could not queue download."));
    }
  }

  function handleStartDownload() {
    if (!info) return;
    const needsAgeCheck = info.age_limit >= 18 || info.platform === "generic";
    const confirmed =
      typeof window !== "undefined" &&
      sessionStorage.getItem("age_confirmed_18") === "true";

    if (needsAgeCheck && !confirmed) {
      setShowAgeModal(true);
      return;
    }
    void queueDownload();
  }

  function handleConfirmAge() {
    if (typeof window !== "undefined") {
      sessionStorage.setItem("age_confirmed_18", "true");
    }
    setShowAgeModal(false);
    setRevealThumb(true);
    void queueDownload();
  }

  async function handlePaste() {
    try {
      const text = await navigator.clipboard.readText();
      if (text) setUrl(text.trim());
    } catch {
      // Clipboard read may be blocked without permission
    }
  }

  const isBusy = job !== null && job.stage !== "ready" && job.stage !== "error";

  return (
    <main className="studio-grid flex min-h-screen flex-col items-center px-4 py-8 text-zinc-100 sm:py-14">
      <div className="w-full max-w-2xl space-y-6">
        <ModeNav active="media" />

        <div className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-zinc-800/80 bg-[#0d0d11]/90 px-3.5 py-2 backdrop-blur-sm">
          <div className="flex items-center gap-2">
            <span
              className={`h-2 w-2 rounded-full ${
                backendOffline
                  ? "bg-red-500"
                  : health
                    ? "bg-emerald-400 shadow-[0_0_8px_rgba(52,211,153,0.8)]"
                    : "bg-zinc-500"
              }`}
            />
            <span className="font-saint-condensed text-xs tracking-wider text-zinc-300 uppercase">
              {backendOffline ? "API Offline" : health ? "Engine Ready" : "Connecting..."}
            </span>
          </div>

          {health?.runtime && (
            <div className="font-saint-condensed flex flex-wrap items-center gap-3 text-xs tracking-wider text-zinc-400 uppercase">
              <span>yt-dlp {health.runtime.yt_dlp_version}</span>
              <span>JS: {health.runtime.js_runtime || "none"}</span>
              <span>FFmpeg: {health.runtime.ffmpeg_available ? "OK" : "Missing"}</span>
              <span>YT Auth: {health.runtime.yt_cookies_configured ? "Ready" : "Off"}</span>
            </div>
          )}
        </div>

        <header className="space-y-4 pt-2 text-center">
          <div className="flex flex-wrap items-center justify-center gap-2">
            <span className="font-saint-condensed rounded border border-red-700/70 bg-red-950/60 px-3 py-0.5 text-xs tracking-wider text-red-200 uppercase">
              YouTube Priority + Age-Restricted
            </span>
            <span className="font-saint-condensed rounded border border-fuchsia-700/70 bg-fuchsia-950/60 px-3 py-0.5 text-xs tracking-wider text-fuchsia-200 uppercase">
              Instagram Reels
            </span>
            <span className="font-saint-condensed rounded border border-zinc-700/80 bg-zinc-900/90 px-3 py-0.5 text-xs tracking-wider text-zinc-300 uppercase">
              18+ Non-DRM Sites
            </span>
          </div>

          <h1 className="font-saint-expanded text-3xl tracking-wider text-white uppercase sm:text-5xl">
            Media Downloader
          </h1>
          <p className="font-saint mx-auto max-w-lg text-sm tracking-wide text-zinc-400">
            Save Video (MP4 up to 4K) or Audio (MP3 / M4A) directly to your local device.
          </p>
        </header>

        <form
          onSubmit={handleFetchInfo}
          className="rounded-2xl border border-zinc-800/90 bg-[#0d0d11]/95 p-2 shadow-[0_18px_50px_rgba(0,0,0,0.65)] backdrop-blur-md"
        >
          <div className="flex flex-col gap-2 sm:flex-row">
            <div className="relative flex flex-1">
              <input
                type="url"
                required
                placeholder="Paste YouTube, Instagram, or supported video URL..."
                value={url}
                onChange={(e) => setUrl(e.target.value)}
                className="w-full rounded-xl border border-zinc-800 bg-[#070709] py-3.5 pr-20 pl-4 text-sm text-zinc-100 placeholder:text-zinc-500 focus:border-red-500/70 focus:outline-none"
              />
              <button
                type="button"
                onClick={handlePaste}
                className="font-saint-condensed absolute top-1/2 right-2.5 -translate-y-1/2 cursor-pointer rounded-lg border border-zinc-700/80 bg-zinc-800/90 px-2.5 py-1 text-xs tracking-wider text-zinc-200 uppercase transition hover:bg-zinc-700"
              >
                Paste
              </button>
            </div>
            <button
              type="submit"
              disabled={loadingInfo || isBusy}
              className="font-saint-expanded cursor-pointer rounded-xl bg-white px-7 py-3.5 text-sm tracking-wider text-black uppercase transition hover:bg-zinc-200 disabled:cursor-not-allowed disabled:opacity-50"
            >
              {loadingInfo ? "Fetching..." : "Fetch"}
            </button>
          </div>
        </form>

        {backendOffline && (
          <div className="flex flex-col gap-2 rounded-xl border border-amber-800/80 bg-amber-950/50 px-4 py-3 text-xs text-amber-200 sm:flex-row sm:items-center sm:justify-between">
            <span>
              Backend API is not reachable at <code className="font-mono">{API_BASE}</code>. Start
              the FastAPI backend (port 8000) or run{" "}
              <code className="font-mono">.\start-dev.ps1</code>.
            </span>
            <button
              type="button"
              onClick={() => void checkBackendHealth()}
              className="font-saint shrink-0 cursor-pointer rounded-lg bg-amber-200 px-3 py-1.5 text-xs text-black transition hover:bg-amber-100"
            >
              Retry
            </button>
          </div>
        )}

        {health?.runtime && !health.runtime.ffmpeg_available && (
          <div className="rounded-xl border border-amber-900/70 bg-amber-950/40 px-4 py-3 text-xs text-amber-200">
            Backend notice: FFmpeg was not detected on PATH. Install FFmpeg to enable 1080p/4K MP4
            merging and MP3 audio extraction.
          </div>
        )}

        {error && (
          <div className="rounded-xl border border-red-800/80 bg-red-950/50 p-4 text-sm text-red-200">
            {error}
          </div>
        )}

        {info && (
          <MediaCard
            apiBase={API_BASE}
            info={info}
            mode={mode}
            selectedQuality={selectedQuality}
            revealThumb={revealThumb}
            job={job}
            isBusy={isBusy}
            onRevealThumb={() => setRevealThumb(true)}
            onSwitchMode={switchMode}
            onSelectQuality={setSelectedQuality}
            onStartDownload={handleStartDownload}
          />
        )}

        <footer className="space-y-1.5 pt-2 text-center text-xs text-zinc-500">
          <p>
            Only download content you own or have permission to save. Widevine/FairPlay/PlayReady
            DRM-protected streams are unsupported.
          </p>
        </footer>
      </div>

      <AgeGateModal
        open={showAgeModal}
        onCancel={() => setShowAgeModal(false)}
        onConfirm={handleConfirmAge}
      />
    </main>
  );
}
