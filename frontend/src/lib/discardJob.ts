/**
 * Fire-and-forget job cleanup when navigating away from or closing a downloader page.
 */
export function discardBackendJob(discardUrl: string): void {
  if (typeof navigator !== "undefined" && typeof navigator.sendBeacon === "function") {
    if (navigator.sendBeacon(discardUrl)) return;
  }
  void fetch(discardUrl, { method: "POST", keepalive: true }).catch(() => {});
}
