"use client";

import Link from "next/link";

type ModeNavProps = {
  active: "media" | "image" | "scrubber";
};

export function ModeNav({ active }: ModeNavProps) {
  return (
    <nav
      aria-label="Downloader Mode"
      className="grid grid-cols-1 gap-1.5 rounded-lg border border-zinc-200 bg-white/95 p-1.5 shadow-sm backdrop-blur-sm sm:grid-cols-3 dark:border-zinc-800/80 dark:bg-[#0d0d11]/90"
    >
      <Link
        href="/"
        className={`font-saint-condensed inline-flex items-center justify-center rounded-md py-2.5 pt-[11px] pb-[9px] text-center text-xs leading-none tracking-widest uppercase transition ${
          active === "media"
            ? "bg-zinc-900 text-white shadow-sm dark:bg-white dark:text-black"
            : "text-zinc-600 hover:bg-zinc-100 hover:text-zinc-900 dark:text-zinc-400 dark:hover:bg-zinc-900 dark:hover:text-white"
        }`}
      >
        Media Downloader (Video / Audio)
      </Link>
      <Link
        href="/image"
        className={`font-saint-condensed inline-flex items-center justify-center rounded-md py-2.5 pt-[11px] pb-[9px] text-center text-xs leading-none tracking-widest uppercase transition ${
          active === "image"
            ? "bg-zinc-900 text-white shadow-sm dark:bg-white dark:text-black"
            : "text-zinc-600 hover:bg-zinc-100 hover:text-zinc-900 dark:text-zinc-400 dark:hover:bg-zinc-900 dark:hover:text-white"
        }`}
      >
        Image Downloader (Photos / Gallery)
      </Link>
      <Link
        href="/scrubber"
        className={`font-saint-condensed inline-flex items-center justify-center rounded-md py-2.5 pt-[11px] pb-[9px] text-center text-xs leading-none tracking-widest uppercase transition ${
          active === "scrubber"
            ? "bg-zinc-900 text-white shadow-sm dark:bg-white dark:text-black"
            : "text-zinc-600 hover:bg-zinc-100 hover:text-zinc-900 dark:text-zinc-400 dark:hover:bg-zinc-900 dark:hover:text-white"
        }`}
      >
        Metadata Scrubber (Privacy / Convert)
      </Link>
    </nav>
  );
}
