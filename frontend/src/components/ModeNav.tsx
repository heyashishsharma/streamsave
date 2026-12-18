"use client";

import Link from "next/link";

type ModeNavProps = {
  active: "media" | "image";
};

export function ModeNav({ active }: ModeNavProps) {
  return (
    <nav
      aria-label="Downloader Mode"
      className="grid grid-cols-2 gap-1.5 rounded-xl border border-zinc-800/80 bg-[#0d0d11]/90 p-1.5 backdrop-blur-sm"
    >
      <Link
        href="/"
        className={`font-saint-condensed rounded-lg py-2 text-center text-xs tracking-widest uppercase transition ${
          active === "media"
            ? "bg-white text-black shadow-sm"
            : "text-zinc-400 hover:bg-zinc-900 hover:text-white"
        }`}
      >
        Media Downloader (Video / Audio)
      </Link>
      <Link
        href="/image"
        className={`font-saint-condensed rounded-lg py-2 text-center text-xs tracking-widest uppercase transition ${
          active === "image"
            ? "bg-white text-black shadow-sm"
            : "text-zinc-400 hover:bg-zinc-900 hover:text-white"
        }`}
      >
        Image Downloader (Photos / Gallery)
      </Link>
    </nav>
  );
}
