# MotionLab Camera Studio

MotionLab is a native desktop webcam app with the existing React workspace embedded in PySide6 Qt WebEngine. Python and MediaPipe follow a face and up to two hands in real time. The studio takes a burst of five JPEGs when it sees a steady face, and lets you mirror the preview, inspect photos, and save individual files or a ZIP.

## Start here

On Windows, run **`setup.bat`** once, then open **`run.bat`**. MotionLab starts its private Flask service and opens a dedicated window automatically. You do not need Chrome, Edge, a localhost bookmark, or a running Vite server.

See [run.md](run.md) for requirements, launch commands, troubleshooting, tests, and the Windows release build. The [desktop change log](DESKTOP_CHANGES.md) records the legacy startup findings and the full file inventory.

## Use the studio

1. Select **Start camera** and allow the native camera prompt. The idle demo is a sample image. The live camera feed and **Local Python** status appear after startup.
2. Face the camera in even light. Raise one or both hands to see the mint hand skeletons; the violet mesh follows your face.
3. With **Auto capture** on, hold a steady face in frame. Capture waits for a stable face, pauses when it leaves the frame, and resumes without discarding any photos. It stops after five.
4. Turn **Auto capture** off if you prefer to start the burst with **Capture 5 photos**. You can pause the burst from the toolbar.
5. Open any thumbnail to inspect or download it, or select **Download all** for a ZIP. The desktop save dialog lets you choose the destination. **Clear gallery** removes the current set and disarms auto capture. **Stop camera** and closing the window both release the webcam.

## Tracking and storage

- MediaPipe's VIDEO trackers return 478 facial landmarks and 21 landmarks per hand. A lightweight smoothing pass reduces visual jitter while retaining responsive movement.
- The app checks framing and steadiness before capture and saves the source frame used for detection, without overlays. **Mirror** controls both the displayed feed and new captures.
- Camera access is opt-in, with no microphone permission. Python receives JPEG frames only through the same-origin loopback server. Neither mode uploads photos, stores photos on disk automatically, or identifies people.
- Gallery photos live in memory. Save the files you want before closing the studio or clearing the gallery. Ask for consent before capturing anyone else.

## Project map

| Path | Purpose |
| --- | --- |
| `desktop/main.py` | Desktop startup, diagnostics, and Qt event loop |
| `desktop/window.py` | Embedded studio, native camera consent, fullscreen, and Save As |
| `desktop/server_manager.py` | Health-checked loopback server startup, request draining, and shutdown |
| `backend/server.py` | Loopback API, local tracking sessions, and built studio hosting |
| `backend/engine.py` | Python MediaPipe tracking |
| `src/vision/` | Webcam lifecycle, browser tracker, landmark rendering, and capture logic |
| `src/App.tsx` | Studio workspace, settings, and gallery |
| `public/models/`, `public/vision/` | Local MediaPipe model and browser runtime files |
| `build_exe.bat`, `packaging/motionlab.spec` | Windowed Windows release build, including Qt and all studio resources |
| `run.md` | Setup, launchers, tests, and troubleshooting |

MediaPipe is provided by Google. Studio fonts are Inter, Manrope, and IBM Plex Mono. See `public/licenses/` for the bundled notices. The demo photo is synthetic and the demo overlay is derived from the same MediaPipe models used for live tracking.