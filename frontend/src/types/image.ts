export type ImageItem = {
  index: number;
  url: string;
  width: number | null;
  height: number | null;
  ext: string;
  label: string;
};

export type ImageFormatOption = {
  id: string;
  label: string;
};

export type ImageInfo = {
  platform: string;
  normalized_url: string;
  title: string;
  author: string | null;
  age_limit: number;
  images: ImageItem[];
  format_options: ImageFormatOption[];
};

export type ImageJobState = {
  job_id: string;
  stage: "queued" | "downloading" | "converting" | "ready" | "error";
  progress: number;
  filename: string | null;
  error: string | null;
};

export type ImageRuntimeHealth = {
  status: string;
  runtime?: {
    pillow_available: boolean;
    gallery_dl_available: boolean;
    ig_cookies_configured: boolean;
    max_image_mb: number;
  };
};
