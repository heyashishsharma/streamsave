import type { Metadata } from "next";
import { Geist, Geist_Mono } from "next/font/google";
import localFont from "next/font/local";
import { BrandLogo } from "@/components/BrandLogo";
import { ThemeToggle } from "@/components/ThemeToggle";
import "./globals.css";

const geistSans = Geist({
  variable: "--font-geist-sans",
  subsets: ["latin"],
});

const geistMono = Geist_Mono({
  variable: "--font-geist-mono",
  subsets: ["latin"],
});

const saintRegular = localFont({
  src: "../fonts/sonar-hubermann-saintregus-semibold.otf",
  weight: "600",
  variable: "--font-saint-regular",
  display: "swap",
});

const saintCondensed = localFont({
  src: "../fonts/sonar-hubermann-saintregus-semiboldcondensed.otf",
  weight: "600",
  variable: "--font-saint-condensed",
  display: "swap",
});

const saintExpanded = localFont({
  src: "../fonts/sonar-hubermann-saintregus-semiboldexpanded.otf",
  weight: "600",
  variable: "--font-saint-expanded",
  display: "swap",
});

export const metadata: Metadata = {
  title: "STREAMSAVE — Media & Image Downloader",
  description:
    "YouTube-priority media downloader supporting 1080p/4K MP4, MP3/M4A audio, age-restricted YouTube videos, Instagram, images, and non-DRM platforms.",
};

const THEME_INIT_SCRIPT = `(function(){try{var t=localStorage.getItem('utube_theme');if(t==='light'){document.documentElement.classList.remove('dark');}else{document.documentElement.classList.add('dark');}}catch(e){}})();`;

export default function RootLayout({ children }: LayoutProps<"/">) {
  return (
    <html
      lang="en"
      suppressHydrationWarning
      className={`${geistSans.variable} ${geistMono.variable} ${saintRegular.variable} ${saintCondensed.variable} ${saintExpanded.variable} h-full dark antialiased`}
    >
      <head>
        <script dangerouslySetInnerHTML={{ __html: THEME_INIT_SCRIPT }} />
      </head>
      <body className="studio-grid min-h-full flex flex-col bg-[#f6f6f8] text-zinc-900 selection:bg-red-500/25 selection:text-zinc-950 dark:bg-[#070709] dark:text-zinc-100 dark:selection:bg-red-500/30 dark:selection:text-white">
        <header className="flex w-full items-center justify-between px-4 pt-4 sm:px-6">
          <BrandLogo />
          <ThemeToggle />
        </header>
        {children}
      </body>
    </html>
  );
}
