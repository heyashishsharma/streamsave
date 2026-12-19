"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { EngineStatusBadge } from "@/components/EngineStatusBadge";
import { ModeNav } from "@/components/ModeNav";
import { ScrubberCard } from "@/components/ScrubberCard";
import type {
  ScrubberHealthResponse,
  ScrubberInspectResponse,
  ScrubberJobStatus,
} from "@/types/scrubber";

const API_BASE = process.env.NEXT_PUBLIC_API_URL || "http://127.0.0.1:8000";

const ACCEPTED_TYPES =
  ".jpg,.jpeg,.png,.webp,.gif,.bmp,.tiff,.mp4,.mov,.webm,.mkv";

function discardScrubberSession(jobId: string): void {
  const url = `${API_BASE}/api/scrubber/jobs/${jobId}/discard`;
  if (typeof navigator !== "undefined" && typeof navigator.sendBeacon === "function") {
    if (navigator.sendBeacon(url)) return;
  }
  void fetch(url, { method: "POST", keepalive: true }).catch(() => {});
}

export default function ScrubberPage() {
  const [health, setHealth] = useState<ScrubberHealthResponse | null>(null);
  const [backendOffline, setBackendOffline] = useState(false);

  const [selectedFile, setSelectedFile] = useState<File | null>(null);
  const [localPreviewUrl, setLocalPreviewUrl] = useState<string | null>(null);
  const [isDragging, setIsDragging] = useState(false);

  const [inspect, setInspect] = useState<ScrubberInspectResponse | null>(null);
  const [selectedFormat, setSelectedFormat] = useState("");
  const [inspecting, setInspecting] = useState(false);
  const [error, setError] = useState("");
  const [job, setJob] = useState<ScrubberJobStatus | null>(null);
  const [downloadingJob, setDownloadingJob] = useState(false);

  const pollTimerRef = useRef<number | null>(null);
  const fileInputRef = useRef<HTMLInputElement | null>(null);
  const previewUrlRef = useRef<string | null>(null);
  const activeJobIdRef = useRef<string | null>(null);
  const mountedRef = useRef(true);

  const stopPolling = useCallback(() => {
    if (pollTimerRef.current !== null) {
      window.clearInterval(pollTimerRef.current);
      pollTimerRef.current = null;
    }
  }, []);

  const clearPreviewUrl = useCallback(() => {
    if (previewUrlRef.current) {
      URL.revokeObjectURL(previewUrlRef.current);
      previewUrlRef.current = null;
    }
    setLocalPreviewUrl(null);
  }, []);

  const fetchHealth = useCallback(async () => {
    try {
      const res = await fetch(`${API_BASE}/api/scrubber/health`, {
        cache: "no-store",
      });
      if (!res.ok) throw new Error("Health endpoint failed");
      const data: ScrubberHealthResponse = await res.json();
      setHealth(data);
      setBackendOffline(false);
    } catch {
      setBackendOffline(true);
    }
  }, []);

  useEffect(() => {
    const initial = window.setTimeout(() => {
      void fetchHealth();
    }, 0);
    const interval = window.setInterval(
      fetchHealth,
      backendOffline ? 2000 : 10000
    );
    return () => {
      window.clearTimeout(initial);
      window.clearInterval(interval);
    };
  }, [backendOffline, fetchHealth]);

  useEffect(() => {
    mountedRef.current = true;
    const discardActiveSession = () => {
      const pendingId = activeJobIdRef.current;
      if (pendingId) {
        activeJobIdRef.current = null;
        discardScrubberSession(pendingId);
      }
    };
    window.addEventListener("pagehide", discardActiveSession);
    return () => {
      window.removeEventListener("pagehide", discardActiveSession);
      mountedRef.current = false;
      stopPolling();
      discardActiveSession();
      if (previewUrlRef.current) {
        URL.revokeObjectURL(previewUrlRef.current);
        previewUrlRef.current = null;
      }
    };
  }, [stopPolling]);

  const uploadAndInspect = useCallback(
    async (file: File): Promise<ScrubberInspectResponse | null> => {
      const maxMb = health?.runtime.max_upload_mb ?? 100;
      if (file.size === 0) {
        setError("Selected file is empty.");
        return null;
      }
      if (file.size > maxMb * 1024 * 1024) {
        setError(`File exceeds the ${maxMb} MB upload limit.`);
        return null;
      }

      const formData = new FormData();
      formData.append("file", file);

      const res = await fetch(`${API_BASE}/api/scrubber/inspect`, {
        method: "POST",
        body: formData,
      });
      const data = await res.json().catch(() => ({}));
      if (!res.ok) {
        throw new Error(data.detail || "Could not inspect uploaded file.");
      }
      return data as ScrubberInspectResponse;
    },
    [health]
  );

  async function handleInspectFile(file: File) {
    stopPolling();
    clearPreviewUrl();
    if (activeJobIdRef.current) {
      discardScrubberSession(activeJobIdRef.current);
      activeJobIdRef.current = null;
    }

    const objectUrl = URL.createObjectURL(file);
    previewUrlRef.current = objectUrl;
    setLocalPreviewUrl(objectUrl);

    setSelectedFile(file);
    setError("");
    setJob(null);
    setInspect(null);
    setInspecting(true);

    try {
      const data = await uploadAndInspect(file);
      if (!data) {
        setInspecting(false);
        return;
      }
      if (!mountedRef.current) {
        discardScrubberSession(data.job_id);
        return;
      }
      activeJobIdRef.current = data.job_id;
      setBackendOffline(false);
      setInspect(data);
      setSelectedFormat(data.format_options[0]?.id || "scrub_original");
    } catch (err: unknown) {
      const msg =
        err instanceof Error
          ? err.message
          : "Network error reaching scrubber API.";
      if (msg.toLowerCase().includes("failed to fetch")) {
        setBackendOffline(true);
      }
      setError(msg);
    } finally {
      setInspecting(false);
    }
  }

  function handleFileInputChange(e: React.ChangeEvent<HTMLInputElement>) {
    const file = e.target.files?.[0];
    if (file) {
      void handleInspectFile(file);
    }
    e.target.value = "";
  }

  function handleDrop(e: React.DragEvent<HTMLDivElement>) {
    e.preventDefault();
    setIsDragging(false);
    if (inspecting || downloadingJob) return;
    const file = e.dataTransfer.files?.[0];
    if (file) {
      void handleInspectFile(file);
    }
  }

  function beginJobPolling(targetJobId: string) {
    pollTimerRef.current = window.setInterval(async () => {
      try {
        const pollRes = await fetch(
          `${API_BASE}/api/scrubber/jobs/${targetJobId}`,
          { cache: "no-store" }
        );
        const status: ScrubberJobStatus = await pollRes.json();
        if (!pollRes.ok) {
          throw new Error(
            (status as unknown as { detail?: string }).detail ||
              "Status check failed."
          );
        }
        setJob(status);

        if (status.stage === "ready") {
          stopPolling();
          activeJobIdRef.current = null;
          setDownloadingJob(false);

          const anchor = document.createElement("a");
          anchor.href = `${API_BASE}/api/scrubber/jobs/${targetJobId}/file`;
          anchor.download = status.filename || "clean_media";
          document.body.appendChild(anchor);
          anchor.click();
          anchor.remove();
        } else if (status.stage === "error") {
          stopPolling();
          setDownloadingJob(false);
          setError(status.error || "Cleaning failed.");
        }
      } catch (err: unknown) {
        stopPolling();
        setDownloadingJob(false);
        setError(
          err instanceof Error ? err.message : "Lost connection during cleaning."
        );
      }
    }, 450);
  }

  async function handleStartScrub() {
    if (!inspect || !selectedFormat) return;
    stopPolling();
    setError("");
    setDownloadingJob(true);

    try {
      let activeJobId = inspect.job_id;

      // Completed jobs delete server temp files on download, so re-upload cleanly
      // if the user triggers another format export for the same selected file.
      if (job?.stage === "ready") {
        if (!selectedFile) {
          throw new Error("Please select the file again to start a new export.");
        }
        if (activeJobIdRef.current) {
          discardScrubberSession(activeJobIdRef.current);
          activeJobIdRef.current = null;
        }
        const refreshed = await uploadAndInspect(selectedFile);
        if (!refreshed) {
          setDownloadingJob(false);
          return;
        }
        if (!mountedRef.current) {
          discardScrubberSession(refreshed.job_id);
          return;
        }
        activeJobIdRef.current = refreshed.job_id;
        setInspect(refreshed);
        activeJobId = refreshed.job_id;
      }

      setJob({
        job_id: activeJobId,
        stage: "scrubbing",
        progress: 10,
        filename: null,
        remaining_metadata_count: null,
        error: null,
      });

      const startRes = await fetch(
        `${API_BASE}/api/scrubber/jobs/${activeJobId}`,
        {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ format_id: selectedFormat }),
        }
      );
      const startData = await startRes.json().catch(() => ({}));
      if (!startRes.ok) {
        throw new Error(startData.detail || "Failed to start cleaning job.");
      }

      beginJobPolling(startData.job_id || activeJobId);
    } catch (err: unknown) {
      setDownloadingJob(false);
      setJob(null);
      setError(
        err instanceof Error ? err.message : "Could not start metadata scrub."
      );
    }
  }

  function handleReset() {
    stopPolling();
    clearPreviewUrl();
    if (activeJobIdRef.current) {
      discardScrubberSession(activeJobIdRef.current);
      activeJobIdRef.current = null;
    }
    setSelectedFile(null);
    setInspect(null);
    setJob(null);
    setError("");
    setSelectedFormat("");
  }

  const runtimeReady = Boolean(
    health?.runtime.pillow_available && health?.runtime.ffmpeg_available
  );

  return (
    <main className="flex flex-1 flex-col items-center px-4 py-4 text-zinc-900 sm:py-8 dark:text-zinc-100">
      <div className="w-full max-w-2xl space-y-6">
        <EngineStatusBadge
          offline={backendOffline}
          ready={runtimeReady}
          readyLabel="Scrubber Ready"
        />

        <ModeNav active="scrubber" />

        {/* Hero Header */}
        <header className="space-y-4 pt-2 text-center">
          <div className="flex flex-wrap items-center justify-center gap-2">
            <span className="font-saint-condensed rounded border border-emerald-300 bg-emerald-50 px-3 py-0.5 text-xs tracking-wider text-emerald-700 uppercase dark:border-emerald-700/70 dark:bg-emerald-950/60 dark:text-emerald-200">
              Images • GIFs • Videos
            </span>
            <span className="font-saint-condensed rounded border border-fuchsia-300 bg-fuchsia-50 px-3 py-0.5 text-xs tracking-wider text-fuchsia-700 uppercase dark:border-fuchsia-700/70 dark:bg-fuchsia-950/60 dark:text-fuchsia-200">
              EXIF &amp; Container Clean
            </span>
            <span className="font-saint-condensed rounded border border-zinc-300 bg-zinc-100 px-3 py-0.5 text-xs tracking-wider text-zinc-700 uppercase dark:border-zinc-700/80 dark:bg-zinc-900/90 dark:text-zinc-300">
              Clean Format Convert
            </span>
          </div>

          <h1 className="font-saint-expanded text-3xl tracking-wider text-zinc-900 uppercase sm:text-5xl dark:text-white">
            Metadata Scrubber
          </h1>
          <p className="font-saint mx-auto max-w-lg text-sm tracking-wide text-zinc-600 dark:text-zinc-400">
            Inspect embedded EXIF, GPS, camera, and container metadata tags, strip
            hidden file metadata cleanly, and export to a safe standard format.
          </p>
        </header>

        {/* Upload Dropzone */}
        <div
          onDragOver={(e) => {
            e.preventDefault();
            if (!inspecting && !downloadingJob) setIsDragging(true);
          }}
          onDragLeave={() => setIsDragging(false)}
          onDrop={handleDrop}
          className={`rounded-lg border p-2 shadow-sm transition-colors dark:bg-[#0d0d11] dark:shadow-[0_20px_50px_rgba(0,0,0,0.6)] ${
            isDragging
              ? "border-emerald-500 bg-emerald-50/70 dark:border-emerald-400 dark:bg-emerald-950/20"
              : "border-zinc-200 bg-white/95 dark:border-zinc-800/90"
          }`}
        >
          <input
            ref={fileInputRef}
            type="file"
            accept={ACCEPTED_TYPES}
            disabled={inspecting || downloadingJob}
            onChange={handleFileInputChange}
            className="hidden"
          />

          <div className="flex flex-col gap-2 sm:flex-row sm:items-center">
            <button
              type="button"
              disabled={inspecting || downloadingJob}
              onClick={() => fileInputRef.current?.click()}
              className="flex flex-1 cursor-pointer flex-col items-start justify-center rounded-md border border-dashed border-zinc-300 bg-zinc-50 px-4 py-3 text-left transition hover:border-zinc-400 hover:bg-zinc-100/80 disabled:cursor-not-allowed disabled:opacity-60 dark:border-zinc-800 dark:bg-[#070709] dark:hover:border-zinc-700"
            >
              <span className="font-saint text-sm text-zinc-900 dark:text-zinc-100">
                {inspecting
                  ? "Scanning uploaded file metadata..."
                  : selectedFile
                    ? `Loaded: ${selectedFile.name}`
                    : "Drop an image, GIF, or video here, or click to browse..."}
              </span>
              <span className="mt-0.5 text-[11px] text-zinc-500 dark:text-zinc-400">
                JPG, PNG, WEBP, GIF, BMP, TIFF, MP4, MOV, WEBM, MKV • Max{" "}
                {health?.runtime.max_upload_mb ?? 100} MB
              </span>
            </button>

            <button
              type="button"
              disabled={inspecting || downloadingJob}
              onClick={() => fileInputRef.current?.click()}
              className="font-saint-expanded inline-flex cursor-pointer items-center justify-center rounded-md bg-zinc-900 px-6 py-3 pt-[14px] pb-[12px] pl-[calc(1.5rem+0.04em)] text-sm leading-none tracking-wider text-white uppercase shadow transition hover:bg-zinc-800 disabled:cursor-not-allowed disabled:opacity-50 dark:bg-white dark:text-black dark:hover:bg-zinc-200"
            >
              {inspecting ? "Scanning..." : "Choose File"}
            </button>
          </div>
        </div>

        {/* Offline Banner */}
        {backendOffline && (
          <div className="flex flex-col justify-between gap-3 rounded-lg border border-amber-300 bg-amber-50 p-4 text-sm text-amber-900 sm:flex-row sm:items-center dark:border-amber-800/70 dark:bg-amber-950/40 dark:text-amber-200">
            <p>
              Backend API is not reachable at{" "}
              <code className="font-mono text-xs">{API_BASE}</code>. Start the
              FastAPI backend (port 8000) or run{" "}
              <code className="font-mono text-xs">.\start-dev.ps1</code>.
            </p>
            <button
              type="button"
              onClick={() => void fetchHealth()}
              className="inline-flex shrink-0 cursor-pointer items-center justify-center rounded-md bg-amber-900 px-3.5 py-2 text-xs font-semibold leading-none text-white transition hover:bg-amber-800 dark:bg-amber-300 dark:text-black dark:hover:bg-amber-200"
            >
              Retry
            </button>
          </div>
        )}

        {/* Error Banner */}
        {error && (
          <div
            role="alert"
            className="rounded-lg border border-red-300 bg-red-50 p-4 text-sm text-red-700 dark:border-red-900/70 dark:bg-red-950/40 dark:text-red-300"
          >
            {error}
          </div>
        )}

        {/* Metadata Inspector & Scrubbing Panel */}
        {inspect && !inspecting && (
          <ScrubberCard
            inspect={inspect}
            localPreviewUrl={localPreviewUrl}
            selectedFormat={selectedFormat}
            job={job}
            isBusy={downloadingJob}
            onSelectFormat={setSelectedFormat}
            onStartScrub={() => void handleStartScrub()}
            onReset={handleReset}
          />
        )}

        <footer className="pt-4 text-center text-xs text-zinc-500 dark:text-zinc-600">
          Uploaded files are processed locally on the backend to strip EXIF and
          container metadata, and temporary files are removed immediately after
          download.
        </footer>
      </div>
    </main>
  );
}
