export type ScrubberMediaKind = "image" | "gif" | "video";

export type ScrubberFormatOption = {
  id: string;
  label: string;
};

export type ScrubberMetadataTag = {
  key: string;
  value: string;
};

export type ScrubberInspectResponse = {
  job_id: string;
  filename: string;
  size_bytes: number;
  media_kind: ScrubberMediaKind;
  width: number | null;
  height: number | null;
  duration: number | null;
  source_ext: string;
  metadata_tags: ScrubberMetadataTag[];
  metadata_count: number;
  format_options: ScrubberFormatOption[];
};

export type ScrubberStage =
  | "inspected"
  | "scrubbing"
  | "verifying"
  | "ready"
  | "error";

export type ScrubberJobStatus = {
  job_id: string;
  stage: ScrubberStage;
  progress: number;
  filename: string | null;
  remaining_metadata_count: number | null;
  error: string | null;
};

export type ScrubberHealthResponse = {
  status: string;
  runtime: {
    pillow_available: boolean;
    ffmpeg_available: boolean;
    ffprobe_available: boolean;
    max_upload_mb: number;
  };
};
