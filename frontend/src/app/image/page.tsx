"use client";

import { useEffect, useRef, useState } from "react";

import { AgeGateModal } from "@/components/AgeGateModal";
import { EngineStatusBadge } from "@/components/EngineStatusBadge";
import { ImageCard } from "@/components/ImageCard";
import { ModeNav } from "@/components/ModeNav";
import { discardBackendJob } from "@/lib/discardJob";
import type { ImageInfo, ImageJobState, ImageRuntimeHealth } from "@/types/image";

const API_BASE = process.env.NEXT_PUBLIC_API_URL || "http://127.0.0.1:8000";

function toFriendlyImageError(err: unknown, fallback: string): string {
  if (err instanceof TypeError && /fetch|network/i.test(err.message)) {
    return `Cannot reach the Image API at ${API_BASE}. Make sure the FastAPI backend is running on port 8000.`;
  }
  return err instanceof Error ? err.message : fallback;
}

export default function ImageDownloaderPage() {
  const [url, setUrl] = useState("");
  const [info, setInfo] = useState<ImageInfo | null>(null);
  const [scope, setScope] = useState<"single" | "all">("single");
  const [selectedIndex, setSelectedIndex] = useState(0);
  const [selectedFormat, setSelectedFormat] = useState("image_original");
  const [loadingInfo, setLoadingInfo] = useState(false);
  const [job, setJob] = useState<ImageJobState | null>(null);
  const [showAgeModal, setShowAgeModal] = useState(false);
  const [revealAdult, setRevealAdult] = useState(false);
  const [error, setError] = useState("");
  const [health, setHealth] = useState<ImageRuntimeHealth | null>(null);
  const [backendOffline, setBackendOffline] = useState(false);
  const activeJobIdRef = useRef<string | null>(null);

  useEffect(() => {
    const cleanupActiveJob = () => {
      const pendingId = activeJobIdRef.current;
      if (pendingId) {
        activeJobIdRef.current = null;
        discardBackendJob(`${API_BASE}/api/image/jobs/${pendingId}/discard`);
      }
    };
    window.addEventListener("pagehide", cleanupActiveJob);
    return () => {
      window.removeEventListener("pagehide", cleanupActiveJob);
      cleanupActiveJob();
    };
  }, []);

  async function checkImageHealth(): Promise<boolean> {
    try {
      const res = await fetch(`${API_BASE}/api/image/health`);
      if (!res.ok) throw new Error("Unhealthy");
      const data: ImageRuntimeHealth = await res.json();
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
      fetch(`${API_BASE}/api/image/health`)
        .then((res) => (res.ok ? res.json() : Promise.reject(new Error("Unhealthy"))))
        .then((data: ImageRuntimeHealth) => {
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
        const res = await fetch(`${API_BASE}/api/image/jobs/${job.job_id}`);
        const data: ImageJobState = await res.json();
        if (!res.ok) throw new Error("Lost connection to image download job.");

        setJob(data);
        if (data.stage === "ready") {
          clearInterval(timer);
          activeJobIdRef.current = null;
          const anchor = document.createElement("a");
          anchor.href = `${API_BASE}/api/image/jobs/${data.job_id}/file`;
          anchor.download = data.filename || "";
          document.body.appendChild(anchor);
          anchor.click();
          anchor.remove();
        } else if (data.stage === "error") {
          clearInterval(timer);
          setError(data.error || "Image download failed.");
        }
      } catch (err: unknown) {
        clearInterval(timer);
        setError(toFriendlyImageError(err, "Image status check failed."));
      }
    }, 800);

    return () => clearInterval(timer);
  }, [job]);

  async function handleFetchInfo(e: React.FormEvent) {
    e.preventDefault();
    if (!url.trim()) return;

    setError("");
    setInfo(null);
    setJob(null);
    setRevealAdult(false);
    setSelectedIndex(0);
    setScope("single");
    setLoadingInfo(true);

    try {
      const res = await fetch(`${API_BASE}/api/image/info`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ url }),
      });
      const data: ImageInfo & { detail?: string } = await res.json();
      setBackendOffline(false);
      if (!res.ok) throw new Error(data.detail || "Failed to fetch image info.");

      setInfo(data);
      setSelectedFormat(data.format_options[0]?.id || "image_original");
    } catch (err: unknown) {
      if (err instanceof TypeError) setBackendOffline(true);
      setError(toFriendlyImageError(err, "Could not extract image info."));
    } finally {
      setLoadingInfo(false);
    }
  }

  async function queueDownload() {
    if (!info) return;
    setError("");
    setJob(null);

    try {
      const res = await fetch(`${API_BASE}/api/image/jobs`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          url: info.normalized_url || url,
          format_id: selectedFormat,
          scope,
          image_index: selectedIndex,
        }),
      });
      const data = await res.json();
      if (!res.ok) throw new Error(data.detail || "Failed to start image download.");

      if (activeJobIdRef.current) {
        discardBackendJob(`${API_BASE}/api/image/jobs/${activeJobIdRef.current}/discard`);
      }
      activeJobIdRef.current = data.job_id;
      setJob({
        job_id: data.job_id,
        stage: "queued",
        progress: 0,
        filename: null,
        error: null,
      });
    } catch (err: unknown) {
      if (err instanceof TypeError) setBackendOffline(true);
      setError(toFriendlyImageError(err, "Could not queue image download."));
    }
  }

  function handleStartDownload() {
    if (!info) return;
    const needsAgeCheck = info.age_limit >= 18;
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
    setRevealAdult(true);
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
    <main className="flex flex-1 flex-col items-center px-4 py-4 text-zinc-900 sm:py-8 dark:text-zinc-100">
      <div className="w-full max-w-2xl space-y-6">
        <EngineStatusBadge offline={backendOffline} ready={Boolean(health)} />

        <ModeNav active="image" />

        <header className="space-y-4 pt-2 text-center">
          <div className="flex flex-wrap items-center justify-center gap-2">
            <span className="font-saint-condensed rounded border border-emerald-300 bg-emerald-50 px-3 py-0.5 text-xs tracking-wider text-emerald-700 uppercase dark:border-emerald-700/70 dark:bg-emerald-950/60 dark:text-emerald-200">
              Direct Image Links
            </span>
            <span className="font-saint-condensed rounded border border-fuchsia-300 bg-fuchsia-50 px-3 py-0.5 text-xs tracking-wider text-fuchsia-700 uppercase dark:border-fuchsia-700/70 dark:bg-fuchsia-950/60 dark:text-fuchsia-200">
              Social Photos &amp; Carousels
            </span>
            <span className="font-saint-condensed rounded border border-red-300 bg-red-50 px-3 py-0.5 text-xs tracking-wider text-red-700 uppercase dark:border-red-700/70 dark:bg-red-950/60 dark:text-red-200">
              HD Video Thumbnails
            </span>
          </div>

          <h1 className="font-saint-expanded text-3xl tracking-wider text-zinc-900 uppercase sm:text-5xl dark:text-white">
            Image Downloader
          </h1>
          <p className="font-saint mx-auto max-w-lg text-sm tracking-wide text-zinc-600 dark:text-zinc-400">
            Save Images (Original, JPG, PNG, WEBP) or full photo carousels directly to your device.
          </p>
        </header>

        <form
          onSubmit={handleFetchInfo}
          className="rounded-lg border border-zinc-200 bg-white/95 p-2 shadow-lg backdrop-blur-md dark:border-zinc-800/90 dark:bg-[#0d0d11]/95 dark:shadow-[0_18px_50px_rgba(0,0,0,0.65)]"
        >
          <div className="flex flex-col gap-2 sm:flex-row">
            <div className="relative flex flex-1">
              <input
                type="url"
                required
                placeholder="Paste image link, Instagram/X post, or YouTube URL..."
                value={url}
                onChange={(e) => setUrl(e.target.value)}
                className="w-full rounded-md border border-zinc-300 bg-zinc-50 py-3 pr-20 pl-4 text-sm text-zinc-900 placeholder:text-zinc-400 focus:border-red-500/70 focus:outline-none dark:border-zinc-800 dark:bg-[#070709] dark:text-zinc-100 dark:placeholder:text-zinc-500"
              />
              <button
                type="button"
                onClick={handlePaste}
                className="font-saint-condensed absolute top-1/2 right-2 -translate-y-1/2 inline-flex cursor-pointer items-center justify-center rounded border border-zinc-300 bg-zinc-200/80 px-2.5 py-1.5 pt-[7px] text-xs leading-none tracking-wider text-zinc-700 uppercase transition hover:bg-zinc-300 dark:border-zinc-700/80 dark:bg-zinc-800/90 dark:text-zinc-200 dark:hover:bg-zinc-700"
              >
                Paste
              </button>
            </div>
            <button
              type="submit"
              disabled={loadingInfo || isBusy}
              className="font-saint-expanded inline-flex cursor-pointer items-center justify-center rounded-md bg-zinc-900 px-7 py-3.5 pt-[15px] pb-[13px] pl-[calc(1.75rem+0.05em)] text-sm leading-none tracking-wider text-white uppercase transition hover:bg-zinc-800 disabled:cursor-not-allowed disabled:opacity-50 dark:bg-white dark:text-black dark:hover:bg-zinc-200"
            >
              {loadingInfo ? "Fetching..." : "Fetch"}
            </button>
          </div>
        </form>

        {backendOffline && (
          <div className="flex flex-col gap-2 rounded-lg border border-amber-300 bg-amber-50 px-4 py-3 text-xs text-amber-900 sm:flex-row sm:items-center sm:justify-between dark:border-amber-800/80 dark:bg-amber-950/50 dark:text-amber-200">
            <span>
              Backend API is not reachable at <code className="font-mono">{API_BASE}</code>. Start
              the FastAPI backend (port 8000) or run{" "}
              <code className="font-mono">npm run dev</code>.
            </span>
            <button
              type="button"
              onClick={() => void checkImageHealth()}
              className="font-saint inline-flex shrink-0 cursor-pointer items-center justify-center rounded-md bg-amber-900 px-3 py-1.5 pt-[7px] text-xs leading-none text-white transition hover:bg-amber-800 dark:bg-amber-200 dark:text-black dark:hover:bg-amber-100"
            >
              Retry
            </button>
          </div>
        )}

        {error && (
          <div className="rounded-lg border border-red-300 bg-red-50 p-4 text-sm text-red-800 dark:border-red-800/80 dark:bg-red-950/50 dark:text-red-200">
            {error}
          </div>
        )}

        {info && (
          <ImageCard
            apiBase={API_BASE}
            info={info}
            scope={scope}
            selectedIndex={selectedIndex}
            selectedFormat={selectedFormat}
            revealAdult={revealAdult}
            job={job}
            isBusy={isBusy}
            onRevealAdult={() => setRevealAdult(true)}
            onSwitchScope={setScope}
            onSelectIndex={setSelectedIndex}
            onSelectFormat={setSelectedFormat}
            onStartDownload={handleStartDownload}
          />
        )}

        <footer className="space-y-1.5 pt-2 text-center text-xs text-zinc-500">
          <p>
            Only download images you own or have permission to save. Protected or login-gated
            private galleries are unsupported.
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
