import { IS_DESKTOP, studioLog } from "../studioEnvironment";
import { EMPTY_DETECTION, type Detection, type Engine, type Point, type TrackingOptions } from "./types";

export type Tracker = {
  mode: Engine;
  detect(frame: HTMLCanvasElement, timestamp: number, settings: TrackingOptions): Promise<Detection>;
  close(): void;
};

export function canvasJpeg(canvas: HTMLCanvasElement, quality: number) {
  return new Promise<Blob>((resolve, reject) => {
    canvas.toBlob((blob) => blob ? resolve(blob) : reject(new Error("Could not encode a photo.")), "image/jpeg", quality);
  });
}

class LocalRequestError extends Error {
  constructor(readonly status: number) { super(`Local tracker returned HTTP ${status}.`); }
}

async function localRequest(path: string, signal: AbortSignal, deadline: number, init?: RequestInit) {
  const request = new AbortController();
  if (signal.aborted) request.abort();
  const onAbort = () => request.abort();
  signal.addEventListener("abort", onAbort, { once: true });
  const timeout = window.setTimeout(onAbort, deadline);
  try {
    const response = await fetch(path, { ...init, signal: request.signal, cache: "no-store", redirect: "error" });
    if (!response.ok) throw new LocalRequestError(response.status);
    return await response.json();
  } finally {
    window.clearTimeout(timeout);
    signal.removeEventListener("abort", onAbort);
  }
}

async function pythonTracker(signal: AbortSignal): Promise<Tracker | null> {
  if (!["localhost", "127.0.0.1", "[::1]"].includes(window.location.hostname)) return null;
  try {
    const health = await localRequest("/api/health", signal, 1000);
    if (health.engine !== "motionlab-python" || !health.ready) {
      if (IS_DESKTOP) studioLog("warn", "The local Python tracker failed its health check");
      return null;
    }

    async function createSession() {
      const { id } = await localRequest("/api/sessions", signal, 2500, { method: "POST" });
      if (typeof id !== "string" || !/^[0-9a-f]{32}$/.test(id)) throw new Error("Invalid vision session.");
      return `/api/sessions/${id}`;
    }
    function discardSession(path: string) {
      void fetch(path, { method: "DELETE", keepalive: true, redirect: "error" }).then((response) => {
        if (!response.ok) throw new LocalRequestError(response.status);
      }).catch((error) => {
        if (!document.hidden) studioLog("warn", "The local vision session could not be released by the page", error);
      });
    }

    let path = await createSession();
    const input = document.createElement("canvas");
    const context = input.getContext("2d");
    if (!context || signal.aborted) {
      discardSession(path);
      signal.throwIfAborted();
      throw new Error("Could not initialize the inference canvas.");
    }
    return {
      mode: "python",
      async detect(frame, _timestamp, options) {
        if (!options.face && !options.hands) return EMPTY_DETECTION;
        const scale = Math.min(1, 720 / Math.max(frame.width, frame.height));
        const width = Math.round(frame.width * scale);
        const height = Math.round(frame.height * scale);
        if (input.width !== width || input.height !== height) {
          input.width = width;
          input.height = height;
        }
        context.drawImage(frame, 0, 0, width, height);
        const body = await canvasJpeg(input, 0.84);
        const track = () => localRequest(`${path}/track?face=${Number(options.face)}&hands=${Number(options.hands)}`, signal, 9000, {
          method: "POST",
          headers: { "Content-Type": "image/jpeg" },
          body,
        });
        try {
          return await track();
        } catch (error) {
          if (!(error instanceof LocalRequestError) || ![404, 410].includes(error.status) || signal.aborted) throw error;
          studioLog("info", "Restarting an expired Python tracking session");
          path = await createSession();
          if (signal.aborted) discardSession(path);
          signal.throwIfAborted();
          return track();
        }
      },
      close() {
        discardSession(path);
      },
    };
  } catch (error) {
    if (IS_DESKTOP && !signal.aborted) studioLog("warn", "Could not start the local Python tracker", error);
    return null;
  }
}

export async function browserTracker(signal: AbortSignal): Promise<Tracker> {
  const { FaceLandmarker, HandLandmarker, FilesetResolver } = await import("@mediapipe/tasks-vision");
  const vision = await FilesetResolver.forVisionTasks("/vision");
  signal.throwIfAborted();
  const face = await FaceLandmarker.createFromOptions(vision, {
    baseOptions: { modelAssetPath: "/models/face_landmarker.task", delegate: "CPU" },
    runningMode: "VIDEO",
    numFaces: 1,
    minFaceDetectionConfidence: 0.55,
    minFacePresenceConfidence: 0.55,
  });
  try {
    signal.throwIfAborted();
    const hands = await HandLandmarker.createFromOptions(vision, {
      baseOptions: { modelAssetPath: "/models/hand_landmarker.task", delegate: "CPU" },
      runningMode: "VIDEO",
      numHands: 2,
      minHandDetectionConfidence: 0.55,
      minHandPresenceConfidence: 0.55,
    });
    if (signal.aborted) {
      hands.close();
      signal.throwIfAborted();
    }
    const coordinates = (points: { x: number; y: number; z: number }[]): Point[] => points.map(({ x, y, z }) => [x, y, z]);
    return {
      mode: "browser",
      async detect(frame, timestamp, options) {
        const facePoints = options.face ? face.detectForVideo(frame, timestamp).faceLandmarks[0] : null;
        return {
          face: facePoints ? coordinates(facePoints) : null,
          hands: options.hands ? hands.detectForVideo(frame, timestamp).landmarks.map(coordinates) : [],
        };
      },
      close() {
        face.close();
        hands.close();
      },
    };
  } catch (error) {
    face.close();
    throw error;
  }
}

export async function selectTracker(signal: AbortSignal) {
  const local = await pythonTracker(signal);
  if (local) return local;
  signal.throwIfAborted();
  return browserTracker(signal);
}