import { useEffect, useRef, useState, type ReactNode } from "react";
import { BookOpen, Camera, ChevronLeft, ChevronRight, Download, FileText, ScanFace, Terminal, Trash2, X } from "lucide-react";
import readme from "../../README.md?raw";
import runGuide from "../../run.md?raw";
import { IS_DESKTOP } from "../studioEnvironment";
import type { Photo } from "../vision/types";

export function downloadUrl(url: string, name: string) {
  const link = document.createElement("a");
  link.href = url;
  link.download = name;
  document.body.append(link);
  link.click();
  link.remove();
}

export function downloadBlob(blob: Blob, name: string) {
  const url = URL.createObjectURL(blob);
  downloadUrl(url, name);
  window.setTimeout(() => URL.revokeObjectURL(url), 10_000);
}

function Modal({ label, close, children, className = "" }: { label: string; close: () => void; children: ReactNode; className?: string }) {
  const ref = useRef<HTMLDialogElement>(null);
  useEffect(() => {
    const dialog = ref.current;
    const previous = document.activeElement;
    if (dialog && !dialog.open) dialog.showModal();
    return () => {
      if (dialog?.open) dialog.close();
      if (previous instanceof HTMLElement && previous.isConnected) previous.focus();
    };
  }, []);
  return (
    <dialog ref={ref} className={`studio-dialog ${className}`} aria-label={label} onCancel={(event) => { event.preventDefault(); close(); }} onClick={(event) => { if (event.target === ref.current) close(); }}>
      <div className="dialog-inner">{children}</div>
    </dialog>
  );
}

function CloseButton({ onClick }: { onClick: () => void }) {
  return <button type="button" className="icon-button dialog-close" title="Close" aria-label="Close" onClick={onClick}><X size={19} aria-hidden="true" /></button>;
}

const steps = [
  { icon: Camera, title: "Allow the camera", body: "Select Start camera and allow webcam access. The demo image will be replaced with your live feed." },
  { icon: ScanFace, title: "Get in frame", body: "Face the camera in good light. Raise either hand to see its landmarks follow your movement." },
  { icon: Download, title: "Save your five photos", body: `With Auto capture on, hold your face steady while five photos are taken. Download them from the gallery before closing ${IS_DESKTOP ? "the studio" : "this tab"}.` },
];

export function GuideDialog({ initial, close }: { initial: "studio" | "python"; close: () => void }) {
  const [page, setPage] = useState(initial);
  return (
    <Modal label="Quick guide" close={close}>
      <div className="dialog-top">
        <span className="dialog-symbol"><BookOpen size={21} aria-hidden="true" /></span><CloseButton onClick={close} />
        <h2>Quick guide</h2>
        <p>Get tracking with MotionLab.</p>
      </div>
      <div className="guide-tabs" aria-label="Guide topic">
        <button type="button" aria-pressed={page === "studio"} onClick={() => setPage("studio")}>Using the studio</button>
        <button type="button" aria-pressed={page === "python"} onClick={() => setPage("python")}><Terminal size={15} aria-hidden="true" /> {IS_DESKTOP ? "Desktop setup" : "Python setup"}</button>
      </div>
      {page === "studio" ? (
        <ol className="guide-steps">
          {steps.map(({ icon: Icon, title, body }) => <li key={title}><span><Icon size={17} aria-hidden="true" /></span><div><h3>{title}</h3><p>{body}</p></div></li>)}
        </ol>
      ) : IS_DESKTOP ? (
        <div className="setup-content">
          <p>MotionLab runs in this window. On Windows, use <strong>run.bat</strong> to launch from source or open the packaged application directly.</p>
          <pre>{"setup.bat\nrun.bat\nrun_dev.bat  (diagnostics)"}</pre>
          <p>See <strong>run.md</strong> for setup, camera permissions and the location of your diagnostic logs. No separate browser is required.</p>
        </div>
      ) : (
        <div className="setup-content">
          <p>Use Python 3.10&ndash;3.12 and Node.js 20.19+ or 22.12+. From the project folder, install the dependencies and build the studio:</p>
          <pre>{"npm ci\npython -m scripts.setup_models\nnpm run build\npython -m pip install -r requirements.txt\npython -m desktop"}</pre>
          <p>The desktop launcher opens the studio automatically. See <strong>run.md</strong> for the separate developer web mode.</p>
        </div>
      )}
      <div className="guide-files">
        <button type="button" className="button button-outline" onClick={() => downloadBlob(new Blob([readme], { type: "text/markdown" }), "README.md")}><FileText size={16} aria-hidden="true" /> README.md <Download size={14} aria-hidden="true" /></button>
        <button type="button" className="button button-outline" onClick={() => downloadBlob(new Blob([runGuide], { type: "text/markdown" }), "run.md")}><FileText size={16} aria-hidden="true" /> run.md <Download size={14} aria-hidden="true" /></button>
      </div>
    </Modal>
  );
}

export function ClearDialog({ count, close, clear }: { count: number; close: () => void; clear: () => void }) {
  return (
    <Modal label="Clear capture gallery" close={close} className="clear-dialog">
      <div className="dialog-top">
        <span className="dialog-symbol"><Trash2 size={20} aria-hidden="true" /></span><CloseButton onClick={close} />
        <h2>Clear the gallery?</h2>
        <p>{count} {count === 1 ? "photo" : "photos"} will be removed from this session. Any downloaded files will be kept. Auto capture will be turned off.</p>
      </div>
      <div className="dialog-actions">
        <button type="button" className="button button-outline" onClick={close}>Cancel</button>
        <button type="button" className="button button-primary" onClick={clear}>Clear photos</button>
      </div>
    </Modal>
  );
}

export function PhotoDialog({ photos, index, setIndex, close }: { photos: Photo[]; index: number; setIndex: (index: number) => void; close: () => void }) {
  const photo = photos[index];
  useEffect(() => {
    const navigate = (event: KeyboardEvent) => {
      if (event.key === "ArrowLeft" && index > 0) setIndex(index - 1);
      if (event.key === "ArrowRight" && index < photos.length - 1) setIndex(index + 1);
    };
    document.addEventListener("keydown", navigate);
    return () => document.removeEventListener("keydown", navigate);
  }, [index, photos.length, setIndex]);
  if (!photo) return null;
  return (
    <Modal label={`Captured photo ${index + 1}`} close={close} className="photo-dialog">
      <div className="photo-dialog-top"><div><h2>Photo {index + 1} <span>of {photos.length}</span></h2><p>{photo.time.toLocaleTimeString([], { hour: "numeric", minute: "2-digit", second: "2-digit" })}</p></div><CloseButton onClick={close} /></div>
      <img src={photo.url} alt={`Camera capture ${index + 1}`} />
      <div className="photo-dialog-bottom">
        <div>
          <button type="button" className="icon-button" aria-label="Previous photo" disabled={index === 0} onClick={() => setIndex(index - 1)}><ChevronLeft size={20} aria-hidden="true" /></button>
          <button type="button" className="icon-button" aria-label="Next photo" disabled={index >= photos.length - 1} onClick={() => setIndex(index + 1)}><ChevronRight size={20} aria-hidden="true" /></button>
        </div>
        <button type="button" className="button button-primary" onClick={() => downloadUrl(photo.url, photo.name)}><Download size={16} aria-hidden="true" /> Download photo</button>
      </div>
    </Modal>
  );
}