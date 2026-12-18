import { useCallback, useEffect, useRef, useState } from "react";
import { DESKTOP_CAMERA_DENIED, DESKTOP_SHUTDOWN, IS_DESKTOP, studioLog } from "../studioEnvironment";
import { distance, FaceGate, nearestHand, smoothDetection } from "./geometry";
import { drawScene } from "./render";
import { browserTracker, canvasJpeg, selectTracker, type Tracker } from "./trackers";
import { EMPTY_DETECTION, EMPTY_READOUT, PHOTO_LIMIT, type CameraPhase, type Detection, type Engine, type Photo, type StudioOptions } from "./types";

const DEFAULT_OPTIONS: StudioOptions = { face: true, hands: true, auto: true, mirror: true };
const CAMERA_ERRORS: Record<string, string> = {
  NotAllowedError: IS_DESKTOP
    ? "Camera access was denied. Retry and allow the camera prompt. Check your system settings allow desktop apps to use the camera."
    : "Camera access was blocked. Allow access in your browser, then try again. If this is an embedded preview, open the studio in its own tab.",
  SecurityError: IS_DESKTOP
    ? "MotionLab cannot access the camera. Check camera permissions in your system settings and restart the studio."
    : "This page cannot access the camera. Open the studio directly over HTTPS or localhost.",
  NotFoundError: "No camera was found. Connect a webcam and try again.",
  NotReadableError: "The camera may be in use. Close other camera apps and try again.",
  AbortError: "The camera could not finish starting. Try again.",
  TimeoutError: "The camera opened but did not deliver video. Reconnect it or close other camera apps and try again.",
};

async function playVideo(video: HTMLVideoElement, signal: AbortSignal) {
  let timeout = 0;
  let cancel: () => void = () => {};
  try {
    const limit = new Promise<never>((_, reject) => {
      cancel = () => reject(new DOMException("Camera start canceled", "AbortError"));
      signal.addEventListener("abort", cancel, { once: true });
      timeout = window.setTimeout(() => reject(new DOMException("Waiting for camera frames timed out", "TimeoutError")), 12_000);
    });
    signal.throwIfAborted();
    await Promise.race([video.play(), limit]);
  } finally {
    window.clearTimeout(timeout);
    signal.removeEventListener("abort", cancel);
  }
}

function createRuntime() {
  return {
    phase: "idle" as CameraPhase,
    options: DEFAULT_OPTIONS,
    controller: null as AbortController | null,
    stream: null as MediaStream | null,
    tracker: null as Tracker | null,
    frameHandle: 0,
    previous: EMPTY_DETECTION,
    smoothed: EMPTY_DETECTION,
    faceMotionUntil: 0,
    handsMotionUntil: 0,
    manual: false,
    gate: new FaceGate(),
    nextShot: 0,
    pending: false,
    generation: 0,
    photos: [] as Photo[],
  };
}

export function useStudio() {
  const videoRef = useRef<HTMLVideoElement>(null);
  const overlayRef = useRef<HTMLCanvasElement>(null);
  const runtime = useRef(createRuntime());
  const [options, setOptions] = useState(DEFAULT_OPTIONS);
  const [phase, setPhase] = useState<CameraPhase>("idle");
  const [engine, setEngine] = useState<Engine | null>(null);
  const [issue, setIssue] = useState("");
  const [resolution, setResolution] = useState({ width: 0, height: 0 });
  const [readout, setReadout] = useState(EMPTY_READOUT);
  const [photos, setPhotos] = useState<Photo[]>([]);
  const [manual, setManual] = useState(false);
  const [hint, setHint] = useState("");
  const [shutter, setShutter] = useState(0);

  const paint = useCallback(() => {
    const state = runtime.current;
    if (overlayRef.current) {
      drawScene(overlayRef.current, videoRef.current, state.phase === "live" || state.phase === "loading", state.smoothed, state.options);
    }
  }, []);

  const changePhase = useCallback((next: CameraPhase) => {
    runtime.current.phase = next;
    setPhase(next);
    paint();
  }, [paint]);

  const releaseCamera = useCallback(() => {
    const state = runtime.current;
    state.controller?.abort();
    state.controller = null;
    cancelAnimationFrame(state.frameHandle);
    if (state.stream) {
      state.stream.getTracks().forEach((track) => track.stop());
      state.stream = null;
      studioLog("info", "Camera stream released");
    }
    if (videoRef.current) videoRef.current.srcObject = null;
    const tracker = state.tracker;
    state.tracker = null;
    try {
      tracker?.close();
    } catch (error) {
      studioLog("error", "Tracker cleanup failed after releasing the camera", error);
    }
    state.previous = EMPTY_DETECTION;
    state.smoothed = EMPTY_DETECTION;
    state.faceMotionUntil = 0;
    state.handsMotionUntil = 0;
    state.gate.reset();
    state.manual = false;
    state.pending = false;
    state.nextShot = 0;
    state.generation += 1;
  }, []);

  const stopCamera = useCallback((error = "") => {
    releaseCamera();
    setEngine(null);
    setManual(false);
    setReadout(EMPTY_READOUT);
    setHint("");
    setIssue(error);
    changePhase(error ? "error" : "idle");
  }, [changePhase, releaseCamera]);

  useEffect(() => {
    const canvas = overlayRef.current;
    const observer = new ResizeObserver(paint);
    if (canvas) observer.observe(canvas);
    const onPageHide = () => stopCamera();
    const onCameraDenied = () => {
      if (runtime.current.phase === "requesting" || runtime.current.phase === "error") stopCamera(CAMERA_ERRORS.NotAllowedError);
    };
    const forgetHold = () => runtime.current.gate.reset();
    window.addEventListener("pagehide", onPageHide);
    window.addEventListener(DESKTOP_SHUTDOWN, onPageHide);
    window.addEventListener(DESKTOP_CAMERA_DENIED, onCameraDenied);
    document.addEventListener("visibilitychange", forgetHold);
    document.addEventListener("fullscreenchange", paint);
    void document.fonts.ready.then(() => { if (overlayRef.current) paint(); });
    paint();
    return () => {
      observer.disconnect();
      window.removeEventListener("pagehide", onPageHide);
      window.removeEventListener(DESKTOP_SHUTDOWN, onPageHide);
      window.removeEventListener(DESKTOP_CAMERA_DENIED, onCameraDenied);
      document.removeEventListener("visibilitychange", forgetHold);
      document.removeEventListener("fullscreenchange", paint);
      releaseCamera();
      runtime.current.photos.forEach((photo) => URL.revokeObjectURL(photo.url));
    };
  }, [paint, releaseCamera, stopCamera]);

  function updateOption(key: keyof StudioOptions, value: boolean) {
    const state = runtime.current;
    const next = { ...state.options, [key]: value };
    state.options = next;
    setOptions(next);
    if (key === "face" || key === "auto") state.gate.reset();
    if (key === "face" && !value) {
      state.manual = false;
      setManual(false);
      setHint("");
    }
    if (key === "auto" && !value && !state.manual) setHint("");
    paint();
  }

  function captureFrame(frame: HTMLCanvasElement) {
    const state = runtime.current;
    state.pending = true;
    const generation = state.generation;
    const output = document.createElement("canvas");
    output.width = frame.width;
    output.height = frame.height;
    const context = output.getContext("2d")!;
    if (state.options.mirror) context.setTransform(-1, 0, 0, 1, output.width, 0);
    context.drawImage(frame, 0, 0);
    void canvasJpeg(output, 0.93).then((blob) => {
      if (state.generation !== generation || state.phase !== "live" || document.hidden ||
          !state.options.face || (!state.manual && !state.options.auto)) return;
      const time = new Date();
      const number = String(state.photos.length + 1).padStart(2, "0");
      const name = `motionlab-${time.toISOString().slice(0, 10)}-${number}.jpg`;
      state.photos = [...state.photos, { blob, url: URL.createObjectURL(blob), name, time }];
      setPhotos(state.photos);
      setShutter((current) => current + 1);
      if (state.photos.length === PHOTO_LIMIT) {
        state.manual = false;
        setManual(false);
        setHint("Capture complete");
      }
    }).catch((error) => {
      if (state.generation === generation) {
        studioLog("error", "Photo encoding failed", error);
        state.manual = false;
        setManual(false);
        updateOption("auto", false);
        setHint("Could not save the photo. Try Capture 5 photos again.");
      }
    }).finally(() => {
      if (state.generation === generation) state.pending = false;
    });
  }

  function processDetection(result: Detection, frame: HTMLCanvasElement, now: number) {
    const state = runtime.current;
    const face = state.options.face ? result.face : null;
    const hands = state.options.hands ? result.hands : [];
    const before = state.previous;
    if (face && before.face && distance(face[1], before.face[1]) > 0.006) state.faceMotionUntil = now + 340;
    if (hands.some((hand) => {
      const previous = nearestHand(hand, before.hands);
      return previous && [0, 4, 8, 12, 16, 20].some((index) => distance(hand[index], previous[index]) > 0.013);
    })) state.handsMotionUntil = now + 340;
    state.previous = { face, hands };
    state.smoothed = smoothDetection(state.previous, state.smoothed);
    paint();

    const readout = { face: Boolean(face), hands: hands.length, faceMoving: Boolean(face) && now < state.faceMotionUntil, handsMoving: hands.length > 0 && now < state.handsMotionUntil };
    setReadout((prior) => prior.face === readout.face && prior.hands === readout.hands &&
      prior.faceMoving === readout.faceMoving && prior.handsMoving === readout.handsMoving ? prior : readout);

    if (state.photos.length >= PHOTO_LIMIT || !state.options.face || !(state.manual || state.options.auto)) return;
    const quality = state.gate.check(face, now);
    setHint(quality === "Ready" ? "Taking photos" : quality);
    if (quality === "Ready" && now >= state.nextShot && !state.pending) {
      state.nextShot = now + 800;
      captureFrame(frame);
    }
  }

  async function startCamera() {
    const state = runtime.current;
    if (state.controller) return;
    if (!window.isSecureContext || !navigator.mediaDevices?.getUserMedia) {
      studioLog("error", "The current environment does not expose the camera API");
      stopCamera(IS_DESKTOP ? "The embedded camera API is unavailable. Restart MotionLab and check the diagnostics log."
        : "Camera access requires HTTPS or localhost. See Quick guide for local setup.");
      return;
    }
    const controller = new AbortController();
    const { signal } = controller;
    state.controller = controller;
    setIssue("");
    changePhase("requesting");

    try {
      studioLog("info", "Requesting the camera (video only)");
      const stream = await navigator.mediaDevices.getUserMedia({
        audio: false,
        video: { width: { ideal: 1280 }, height: { ideal: 720 }, facingMode: { ideal: "user" } },
      });
      if (signal.aborted) {
        stream.getTracks().forEach((track) => track.stop());
        return;
      }
      state.stream = stream;
      stream.getVideoTracks().forEach((track) => track.addEventListener("ended", () => {
        if (!signal.aborted) {
          studioLog("warn", "Camera device disconnected");
          stopCamera("The camera disconnected. Reconnect it to continue.");
        }
      }, { once: true }));
      const video = videoRef.current!;
      video.srcObject = stream;
      await playVideo(video, signal);
      if (signal.aborted) return;
      studioLog("info", `Camera ready (${video.videoWidth}x${video.videoHeight})`);
      setResolution({ width: video.videoWidth, height: video.videoHeight });
      changePhase("loading");

      const tracker = await selectTracker(signal);
      if (signal.aborted) {
        tracker.close();
        return;
      }
      state.tracker = tracker;
      setEngine(tracker.mode);
      studioLog("info", `Selected ${tracker.mode} tracking`);
      changePhase("live");

      const frame = document.createElement("canvas");
      const context = frame.getContext("2d");
      if (!context) throw new Error("Could not initialize the frame canvas.");
      let lastVideoTime = -1;
      let nextFrame = 0;

      const tick = async (now: number) => {
        if (signal.aborted || !state.tracker) return;
        if (document.hidden || now < nextFrame || video.readyState < 2 || video.currentTime === lastVideoTime) {
          state.frameHandle = requestAnimationFrame(tick);
          return;
        }
        lastVideoTime = video.currentTime;
        const scale = Math.min(1, 1920 / Math.max(video.videoWidth, video.videoHeight));
        const width = Math.round(video.videoWidth * scale);
        const height = Math.round(video.videoHeight * scale);
        if (frame.width !== width || frame.height !== height) {
          frame.width = width;
          frame.height = height;
          setResolution({ width: video.videoWidth, height: video.videoHeight });
        }
        try {
          context.drawImage(video, 0, 0, width, height);
        } catch (error) {
          studioLog("error", "The camera stopped delivering usable frames", error);
          stopCamera("The camera feed failed. Reconnect it and start the camera again.");
          return;
        }
        const activeTracker = state.tracker;
        try {
          const result = await activeTracker.detect(frame, now, state.options);
          if (!signal.aborted && !document.hidden) processDetection(result, frame, now);
          nextFrame = now + Math.min(250, Math.max(62, (performance.now() - now) * 1.2));
        } catch (error) {
          if (signal.aborted) return;
          studioLog("error", `${activeTracker.mode} tracking failed`, error);
          if (activeTracker.mode === "python") {
            activeTracker.close();
            state.tracker = null;
            state.gate.reset();
            state.previous = EMPTY_DETECTION;
            state.smoothed = EMPTY_DETECTION;
            setReadout(EMPTY_READOUT);
            changePhase("loading");
            try {
              const backup = await browserTracker(signal);
              if (signal.aborted) { backup.close(); return; }
              state.tracker = backup;
              setEngine(backup.mode);
              studioLog("info", "Browser tracking fallback is ready");
              changePhase("live");
            } catch (backupError) {
              if (!signal.aborted) {
                studioLog("error", "Browser tracking fallback failed", backupError);
                stopCamera("Neither the Python nor browser tracker could start. Check the Quick guide for setup help.");
              }
            }
          } else {
            stopCamera("Tracking stopped unexpectedly. Restart the camera or check Quick guide for setup help.");
          }
        }
        if (!signal.aborted) state.frameHandle = requestAnimationFrame(tick);
      };
      state.frameHandle = requestAnimationFrame(tick);
    } catch (error) {
      if (signal.aborted) return;
      studioLog("error", "Camera or tracking initialization failed", error);
      const name = error instanceof Error || error instanceof DOMException ? error.name : "";
      stopCamera(CAMERA_ERRORS[name] ?? (state.phase === "loading"
        ? "The tracking models could not start. Check Quick guide for setup help."
        : "The camera could not start. Check that it is connected and try again."));
    }
  }

  const isBurst = manual || (options.auto && options.face && photos.length > 0 && photos.length < PHOTO_LIMIT);

  function toggleCapture() {
    const state = runtime.current;
    if (state.phase !== "live" || !state.options.face || state.photos.length >= PHOTO_LIMIT) return;
    if (isBurst) {
      state.manual = false;
      setManual(false);
      updateOption("auto", false);
      setHint("Capture paused");
      return;
    }
    state.manual = true;
    state.gate.reset();
    setManual(true);
    setHint("Waiting for a face");
  }

  function clearGallery() {
    const state = runtime.current;
    state.generation += 1;
    state.pending = false;
    state.manual = false;
    state.nextShot = 0;
    state.photos.forEach((photo) => URL.revokeObjectURL(photo.url));
    state.photos = [];
    setManual(false);
    setPhotos([]);
    setHint("");
    updateOption("auto", false);
  }

  return {
    videoRef, overlayRef, options, phase, engine, issue, resolution, readout, photos, hint, shutter,
    isBurst, armed: options.face && (options.auto || manual), updateOption, startCamera, stopCamera, toggleCapture, clearGallery,
  };
}

export type Studio = ReturnType<typeof useStudio>;