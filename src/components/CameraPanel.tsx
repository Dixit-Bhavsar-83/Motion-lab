import { useEffect, useRef, useState } from "react";
import { Aperture, Check, CircleAlert, FlipHorizontal, LoaderCircle, Maximize2, Minimize2, Square, Video } from "lucide-react";
import { SAMPLE_SIZE } from "../vision/render";
import { PHOTO_LIMIT } from "../vision/types";
import type { Studio } from "../vision/useStudio";

export function CameraPanel({ studio }: { studio: Studio }) {
  const stage = useRef<HTMLDivElement>(null);
  const [expanded, setExpanded] = useState(false);
  const [fallback, setFallback] = useState(false);
  const live = studio.phase === "live";
  const loading = studio.phase === "loading";
  const requesting = studio.phase === "requesting";
  const showVideo = live || loading;
  const started = showVideo || requesting;
  const complete = studio.photos.length === PHOTO_LIMIT;
  const size = showVideo ? studio.resolution : SAMPLE_SIZE;

  useEffect(() => {
    const sync = () => setExpanded(document.fullscreenElement === stage.current);
    const escape = (event: KeyboardEvent) => { if (event.key === "Escape") setFallback(false); };
    document.addEventListener("fullscreenchange", sync);
    document.addEventListener("keydown", escape);
    return () => {
      document.removeEventListener("fullscreenchange", sync);
      document.removeEventListener("keydown", escape);
    };
  }, []);

  async function toggleFullscreen() {
    if (fallback) { setFallback(false); return; }
    if (document.fullscreenElement === stage.current) {
      await document.exitFullscreen();
      return;
    }
    try {
      if (!stage.current?.requestFullscreen) throw new Error("Fullscreen unavailable");
      await stage.current.requestFullscreen();
    } catch {
      setFallback(true);
    }
  }

  const fullscreenLabel = expanded || fallback ? "Exit fullscreen" : "Expand preview";
  const canCapture = live && studio.options.face && !complete;
  const captureLabel = complete ? "5 photos captured" : studio.isBurst && canCapture ? "Pause capture" : "Capture 5 photos";
  const cameraLabel = live ? "Stop camera" : started ? "Cancel start" : "Start camera";
  const serviceText = requesting ? "Opening camera" : loading ? "Loading tracking" : live ? "Live camera" : "Demo preview";

  return (
    <section className="camera-panel" aria-label="Camera preview and capture controls">
      <div className={`camera-stage${fallback ? " is-expanded" : ""}`} ref={stage}>
        {!showVideo && <img className={`stage-media demo-media${studio.options.mirror ? "" : " is-mirrored"}`} src="/images/studio-preview.jpg" alt="Sample camera feed showing a woman raising her hand" fetchPriority="high" />}
        <video ref={studio.videoRef} className={`stage-media camera-media${studio.options.mirror ? " is-mirrored" : ""}${showVideo ? " is-visible" : ""}`} muted playsInline aria-label="Your camera feed" />
        <div className="camera-grid" aria-hidden="true" />
        <div className="camera-shade" aria-hidden="true" />
        <div className="viewfinder" aria-hidden="true">
          <i /><i /><i /><i />
          {(loading || (live && studio.armed && !studio.readout.face && !complete)) && <span className="scan-line" />}
        </div>
        <canvas className="landmarks" ref={studio.overlayRef} aria-hidden="true" />
        {live && studio.shutter > 0 && <div key={studio.shutter} className="shutter-flash" aria-hidden="true" />}

        <div className="stage-top">
          <span className={`source-badge${live ? " is-live" : ""}`}>
            {requesting || loading ? <LoaderCircle className="spin" size={13} aria-hidden="true" /> : <span className="source-dot" />}
            {serviceText}
          </span>
          <button type="button" className="stage-tool" title={fullscreenLabel} aria-label={fullscreenLabel} onClick={() => void toggleFullscreen()}>
            {expanded || fallback ? <Minimize2 size={17} aria-hidden="true" /> : <Maximize2 size={17} aria-hidden="true" />}
          </button>
        </div>

        {live && (studio.armed || complete) && studio.hint && (
          <div className="stage-capture-hint" role="status">
            {complete ? <Check size={14} aria-hidden="true" /> : <Aperture size={14} aria-hidden="true" />}
            <span>{studio.hint}</span><span className="stage-count">{studio.photos.length}/{PHOTO_LIMIT}</span>
          </div>
        )}

        <div className="stage-bottom">
          <div className="stage-legend" aria-label="Landmark color key">
            <span className={studio.options.face ? "" : "is-off"}><i className="face-key" />Face mesh</span>
            <span className={studio.options.hands ? "" : "is-off"}><i className="hand-key" />Hand landmarks</span>
          </div>
          <span className="stage-resolution">{size.width} &times; {size.height}</span>
        </div>
      </div>

      <div className="camera-toolbar">
        <div className="toolbar-actions">
          <button type="button" className="button button-primary" onClick={() => started ? studio.stopCamera() : void studio.startCamera()}>
            {requesting || loading ? <LoaderCircle size={17} className="spin" aria-hidden="true" /> : live ? <Square size={15} aria-hidden="true" /> : <Video size={18} aria-hidden="true" />}
            {cameraLabel}
          </button>
          <button type="button" className="button button-outline capture-button" onClick={studio.toggleCapture} disabled={!canCapture} title={!canCapture && !complete ? "Start the camera with face tracking enabled" : undefined}>
            {complete ? <Check size={17} aria-hidden="true" /> : <Aperture size={17} aria-hidden="true" />}
            {captureLabel}
          </button>
        </div>
        <button type="button" className="button button-plain mirror-button" title="Mirror view" aria-label="Mirror view" aria-pressed={studio.options.mirror} onClick={() => studio.updateOption("mirror", !studio.options.mirror)}>
          <FlipHorizontal size={17} aria-hidden="true" /><span>Mirror</span>
        </button>
      </div>

      {studio.issue && <div className="camera-error" role="alert"><CircleAlert size={17} aria-hidden="true" /><p>{studio.issue}</p></div>}
      {!studio.armed && live && !complete && studio.hint && <p className="camera-note" role="status">{studio.hint}</p>}
    </section>
  );
}