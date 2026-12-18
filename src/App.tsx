import { useState } from "react";
import { Aperture, ArrowUpRight, BookOpen, ChevronRight, Download, Hand, Image, Lightbulb, LockKeyhole, ScanFace, ShieldCheck, Trash2 } from "lucide-react";
import { CameraPanel } from "./components/CameraPanel";
import { ClearDialog, downloadBlob, GuideDialog, PhotoDialog } from "./components/StudioDialogs";
import { IS_DESKTOP, studioLog } from "./studioEnvironment";
import { PHOTO_LIMIT } from "./vision/types";
import { useStudio, type Studio } from "./vision/useStudio";

function Logo() {
  return (
    <div className="brand" aria-label="MotionLab">
      <span className="brand-mark" aria-hidden="true">
        <svg width="23" height="23" viewBox="0 0 24 24" fill="none">
          <path d="M8 4.75H5.75a1 1 0 0 0-1 1V8m14.5 0V5.75a1 1 0 0 0-1-1H16M4.75 16v2.25a1 1 0 0 0 1 1H8m8 0h2.25a1 1 0 0 0 1-1V16" stroke="currentColor" strokeWidth="1.65" strokeLinecap="round" />
          <circle cx="12" cy="12" r="3.2" stroke="currentColor" strokeWidth="1.65" />
          <circle cx="12" cy="12" r="0.85" fill="currentColor" />
        </svg>
      </span>
      <span>MotionLab</span>
    </div>
  );
}

const SWITCHES = [
  { key: "face", icon: ScanFace, title: "Face tracking", subtitle: "Follow facial landmarks", variant: "violet" },
  { key: "hands", icon: Hand, title: "Hand tracking", subtitle: "Track up to two hands", variant: "mint" },
  { key: "auto", icon: Aperture, title: "Auto capture", subtitle: "Take 5 photos when a face is found", variant: "blue" },
] as const;

function Sidebar({ studio }: { studio: Studio }) {
  const live = studio.phase === "live";
  const connecting = studio.phase === "loading" || studio.phase === "requesting";
  const face = live && studio.options.face && studio.readout.face;
  const hands = live && studio.options.hands ? studio.readout.hands : 0;
  const faceStatus = !studio.options.face ? "Disabled" : face ? (studio.readout.faceMoving ? "Moving" : "Detected") : live ? "Searching" : "Not detected";
  const handsStatus = !studio.options.hands ? "Disabled" : hands ? `${hands} ${hands === 1 ? "hand" : "hands"}${studio.readout.handsMoving ? " moving" : " detected"}` : live ? "Searching" : "Not detected";

  return (
    <aside className="sidebar" aria-label="Tracking controls and session status">
      <section className="panel tracking-panel" aria-labelledby="tracking-title">
        <div className="panel-heading">
          <h2 id="tracking-title">Tracking controls</h2>
          <p>Choose what the camera detects.</p>
        </div>
        <div className="tracking-list">
          {SWITCHES.map(({ key, icon: Icon, title, subtitle, variant }) => {
            const disabled = key === "auto" && !studio.options.face;
            return (
              <button key={key} type="button" role="switch" className="setting-row" aria-checked={studio.options[key] && !disabled} aria-labelledby={`option-${key}`} aria-describedby={`option-${key}-description`} disabled={disabled} onClick={() => studio.updateOption(key, !studio.options[key])}>
                <span className={`setting-icon icon-${variant}`}><Icon size={18} strokeWidth={1.8} aria-hidden="true" /></span>
                <span className="option-copy">
                  <span id={`option-${key}`} className="option-title">{title}</span>
                  <span id={`option-${key}-description`} className="option-description">{disabled ? "Enable face tracking first" : subtitle}</span>
                </span>
                <span className="switch-track" aria-hidden="true"><span /></span>
              </button>
            );
          })}
        </div>
      </section>

      <section className="panel status-panel" aria-labelledby="status-title">
        <div className="status-heading">
          <h2 id="status-title">Detection status</h2>
          <span className={`session-state${live ? " is-live" : ""}`} aria-live="polite"><i />{live ? "Active" : connecting ? "Starting" : "Standby"}</span>
        </div>
        <dl className="status-list">
          <div><dt><i className="face-key" />Face</dt><dd className={face ? "has-detection" : ""}>{faceStatus}</dd></div>
          <div><dt><i className="hand-key" />Hands</dt><dd className={hands ? "has-detection" : ""}>{handsStatus}</dd></div>
          {studio.engine && <div className="engine-readout"><dt>Engine</dt><dd>{studio.engine === "python" ? "Local Python" : "In browser"}</dd></div>}
        </dl>
      </section>

      <div className="studio-tip">
        <Lightbulb size={19} strokeWidth={1.7} aria-hidden="true" />
        <div><h3>For best results</h3><p>Use even lighting and keep your face and hands in frame.</p></div>
      </div>
    </aside>
  );
}

export default function App() {
  const studio = useStudio();
  const [guide, setGuide] = useState<"studio" | "python" | null>(null);
  const [photoIndex, setPhotoIndex] = useState<number | null>(null);
  const [confirmClear, setConfirmClear] = useState(false);
  const [exporting, setExporting] = useState(false);
  const [exportError, setExportError] = useState("");

  async function downloadAll() {
    if (exporting || studio.photos.length === 0) return;
    setExporting(true);
    setExportError("");
    try {
      const { zipSync } = await import("fflate");
      const files = Object.fromEntries(await Promise.all(studio.photos.map(async ({ name, blob }) => [name, new Uint8Array(await blob.arrayBuffer())] as const)));
      const zip = zipSync(files, { level: 0 });
      downloadBlob(new Blob([new Uint8Array(zip)], { type: "application/zip" }), `motionlab-${new Date().toISOString().slice(0, 10)}.zip`);
    } catch (error) {
      studioLog("error", "Gallery ZIP export failed", error);
      setExportError("Could not create the ZIP. You can still download each photo from its preview.");
    } finally {
      setExporting(false);
    }
  }

  return (
    <>
      <header className="topbar">
        <div className="container-width topbar-inner flex items-center justify-between">
          <div className="flex items-center">
            <Logo />
            <span className="header-divider" />
            <span className="header-location">Workspace</span>
          </div>
          <button type="button" className="button button-outline guide-button" onClick={() => setGuide("studio")}><BookOpen size={16} aria-hidden="true" /> Quick guide <ChevronRight className="guide-arrow" size={14} aria-hidden="true" /></button>
        </div>
      </header>

      <main className="container-width">
        <div className="workspace-heading">
          <div>
            <div className="eyebrow"><span /> VISION WORKSPACE</div>
            <h1>Camera Studio</h1>
            <p>Real-time face and hand tracking with automatic photo capture.</p>
          </div>
          <div className="privacy-badge"><ShieldCheck size={16} strokeWidth={1.9} aria-hidden="true" /> On-device processing</div>
        </div>

        <div className="workspace-grid">
          <CameraPanel studio={studio} />
          <Sidebar studio={studio} />

          <section className="gallery" aria-labelledby="gallery-title">
            <div className="gallery-header">
              <div>
                <div className="gallery-title"><h2 id="gallery-title">Capture gallery</h2><span className="gallery-count" role="status" aria-label={`${studio.photos.length} of ${PHOTO_LIMIT} photos captured`}>{studio.photos.length} / {PHOTO_LIMIT}</span></div>
                <p>Photos from your current session.</p>
              </div>
              <div className="gallery-actions">
                <button type="button" className="button button-outline export-button" onClick={() => void downloadAll()} disabled={studio.photos.length === 0 || exporting}><Download size={16} aria-hidden="true" />{exporting ? "Preparing ZIP" : "Download all"}</button>
                <button type="button" className="icon-button" aria-label="Clear gallery" title="Clear gallery" disabled={studio.photos.length === 0} onClick={() => setConfirmClear(true)}><Trash2 size={16} aria-hidden="true" /></button>
              </div>
            </div>
            <ol className="gallery-grid">
              {Array.from({ length: PHOTO_LIMIT }, (_, index) => {
                const photo = studio.photos[index];
                const number = String(index + 1).padStart(2, "0");
                return (
                  <li key={index} className="gallery-item">
                    {photo ? (
                      <button type="button" className="gallery-photo" onClick={() => setPhotoIndex(index)} aria-label={`View photo ${index + 1}`}>
                        <img src={photo.url} alt="" /><span className="photo-number">{number}</span>
                      </button>
                    ) : (
                      <div className="gallery-placeholder" aria-label={`Photo slot ${index + 1}, empty`}>
                        <span className="photo-number" aria-hidden="true">{number}</span><Image size={23} strokeWidth={1.35} aria-hidden="true" />
                      </div>
                    )}
                  </li>
                );
              })}
            </ol>
            {exportError && <p className="export-error" role="alert">{exportError}</p>}
          </section>
        </div>

        <footer className="workspace-footer">
          <span><LockKeyhole size={14} aria-hidden="true" /> Photos are kept for this session only.</span>
          <button type="button" onClick={() => setGuide("python")}>{IS_DESKTOP ? "Desktop setup" : "Python setup"} <ArrowUpRight size={14} aria-hidden="true" /></button>
        </footer>
      </main>

      {guide && <GuideDialog initial={guide} close={() => setGuide(null)} />}
      {photoIndex !== null && <PhotoDialog photos={studio.photos} index={photoIndex} setIndex={setPhotoIndex} close={() => setPhotoIndex(null)} />}
      {confirmClear && <ClearDialog count={studio.photos.length} close={() => setConfirmClear(false)} clear={() => { studio.clearGallery(); setConfirmClear(false); setExportError(""); }} />}
    </>
  );
}
