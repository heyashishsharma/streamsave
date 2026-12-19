"use client";

import Link from "next/link";

export function BrandLogo() {
  return (
    <Link
      href="/"
      aria-label="STREAMSAVE Home"
      className="group inline-flex items-center gap-2.5 select-none"
    >
      <span className="relative flex h-8 w-8 shrink-0 items-center justify-center rounded-md border border-red-500/40 bg-gradient-to-br from-red-600 to-rose-700 text-white shadow-[0_4px_14px_rgba(220,38,38,0.35)] transition group-hover:shadow-[0_4px_18px_rgba(220,38,38,0.5)]">
        <svg
          viewBox="0 0 24 24"
          fill="none"
          aria-hidden="true"
          className="h-4.5 w-4.5 transition-transform duration-200 group-hover:translate-y-[1px]"
        >
          <path
            d="M12 4.5v9.5m0 0-3.75-3.75M12 14l3.75-3.75"
            stroke="currentColor"
            strokeWidth="2.3"
            strokeLinecap="round"
            strokeLinejoin="round"
          />
          <path
            d="M5.5 16.5v1.75A1.25 1.25 0 0 0 6.75 19.5h10.5a1.25 1.25 0 0 0 1.25-1.25V16.5"
            stroke="currentColor"
            strokeWidth="2.3"
            strokeLinecap="round"
          />
        </svg>
      </span>

      <span className="font-saint inline-flex items-center pt-[2px] text-lg leading-none tracking-[-0.02em] uppercase sm:text-xl">
        <span className="text-zinc-900 dark:text-white">STREAM</span>
        <span className="text-red-600 dark:text-red-500">SAVE</span>
      </span>
    </Link>
  );
}
