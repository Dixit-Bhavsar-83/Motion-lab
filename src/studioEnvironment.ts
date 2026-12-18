export const IS_DESKTOP = typeof navigator !== "undefined" && navigator.userAgent.includes("MotionLabDesktop/");
export const DESKTOP_SHUTDOWN = "motionlab:shutdown";
export const DESKTOP_CAMERA_DENIED = "motionlab:camera-denied";

export function studioLog(level: "info" | "warn" | "error", message: string, error?: unknown) {
  if (level === "info" && !IS_DESKTOP) return;
  const detail = error instanceof Error ? (error.stack ?? `${error.name}: ${error.message}`)
    : error instanceof DOMException ? `${error.name}: ${error.message}` : error == null ? "" : String(error);
  console[level](`[MotionLab] ${message}${detail ? `\n${detail}` : ""}`);
}