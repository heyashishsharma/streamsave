import type { Metadata } from "next";
import { Geist, Geist_Mono } from "next/font/google";
import localFont from "next/font/local";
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
  title: "UTUBE Media Downloader — Video (MP4) & Audio (MP3/M4A)",
  description:
    "YouTube-priority media downloader supporting 1080p/4K MP4, MP3/M4A audio, age-restricted YouTube videos, Instagram, and non-DRM external platforms.",
};

export default function RootLayout({ children }: LayoutProps<"/">) {
  return (
    <html
      lang="en"
      className={`${geistSans.variable} ${geistMono.variable} ${saintRegular.variable} ${saintCondensed.variable} ${saintExpanded.variable} h-full dark antialiased`}
    >
      <body className="min-h-full flex flex-col bg-[#070709] text-zinc-100 selection:bg-red-500/30 selection:text-white">
        {children}
      </body>
    </html>
  );
}
