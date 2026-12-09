export type FormatOption = {
  id: string;
  label: string;
  height?: number | null;
  codec?: string;
  bitrate?: string;
};

export type MediaInfo = {
  platform: "youtube" | "instagram" | "generic";
  normalized_url: string;
  title: string;
  thumbnail: string | null;
  duration: number | null;
  uploader: string | null;
  age_limit: number;
  video_options: FormatOption[];
  audio_options: FormatOption[];
};

export type JobState = {
  job_id: string;
  stage: "queued" | "downloading" | "merging" | "ready" | "error";
  progress: number;
  filename: string | null;
  error: string | null;
};

export type RuntimeHealth = {
  status: string;
  runtime?: {
    yt_dlp_version: string;
    js_runtime: string | null;
    ffmpeg_available: boolean;
    ffprobe_available: boolean;
    yt_cookies_configured: boolean;
    ig_cookies_configured: boolean;
    pot_provider_url: string | null;
  };
};
