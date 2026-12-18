# MotionLab Desktop Upgrade

## Startup Investigation

- The former `python -m backend.server` entry point only started a blocking Flask loop. It never created a Qt application or a window. When its port was free it stayed running; no early-return or daemon-thread exit was present in that command.
- Starting another server on the original fixed port 8000 reproduced `Address already in use` and exit code 1. That can look like a window closing when a launcher hides its console. The exact cause on the original Windows machine was not observed.
- The inspected checkout had no `dist/` and lacked both MediaPipe model files. Without `dist/`, the old page returned HTTP 503 even while the server was alive. Missing models affect inference, not the Flask CLI's lifetime. The setup now verifies the models and the desktop preflights the complete build before starting Flask.
- Camera acquisition remains in the React media stream. There is no competing `cv2.VideoCapture` path. The Qt shell grants only the local studio's video permission and stops the stream before destroying the view and shutting down Flask.

## Verified In Development

- The actual Qt entry point loaded the built React studio and relaunched twice with port 8000 occupied. The private Flask socket closed cleanly each time.
- On Linux Qt WebEngine with a virtual camera, the studio denied then re-requested permission, tracked a face and hand with Python MediaPipe, captured both five-photo bursts, saved a real JPEG and ZIP, and ended the video track when the window closed.
- A missing build produced a native startup dialog and a traceback in the log. An in-window frontend load failure left Flask running and recovered via **Retry loading**.
- The standalone Vite/browser inference flow and the relocated Linux PyInstaller bundle were exercised. The frozen bundle mounted the UI and answered face and hand inference requests using its packaged models.

Windows `.bat` execution, the Windows-generated EXE, Windows native dialogs, and a physical webcam were not exercised in the Linux test environment. Follow the Windows launch workflow and verify the complete release folder on Windows before distributing it.

## Modified Files

| Path | Change |
| --- | --- |
| `.gitignore` | Exclude logs and packaging artifacts. |
| `backend/engine.py` | Log actual model initialization, load immutable model bytes, and close both trackers. |
| `backend/server.py` | Keep all routes and add a shutdown hook, WASM MIME handling, and a clear developer-only startup banner. |
| `src/App.tsx` | Context-aware setup label and export failure diagnostics. |
| `src/components/StudioDialogs.tsx` | Keep the existing guide and downloads while updating instructions for app and web use. |
| `src/vision/trackers.ts` | Diagnose local tracker failures and recover an expired Python session. |
| `src/vision/useStudio.ts` | Explicit native-close camera cleanup, bounded playback startup, and camera/tracker diagnostics. |
| `requirements.txt` | Add PySide6 and the direct Werkzeug dependency. |
| `README.md`, `run.md` | Desktop-first workflow, packaging, troubleshooting, and verification. |

## New Or Restored Files

| Path | Purpose |
| --- | --- |
| `desktop/__init__.py`, `desktop/__main__.py`, `desktop/main.py` | Native Python entry points and application event loop. |
| `desktop/config.py`, `desktop/diagnostics.py` | Source/frozen resource paths, writable log directories, and runtime diagnostics. |
| `desktop/server_manager.py` | Health-checked non-daemon service, atomic loopback port selection, and request draining. |
| `desktop/window.py`, `desktop/assets/motionlab.ico` | Qt window, origin restrictions, camera prompts, fullscreen, downloads, and Windows icon. |
| `desktop/test_server_manager.py` | Server lifecycle and startup failure tests. |
| `scripts/__init__.py`, `scripts/setup_models.py` | Repair and verify model assets during source setup. |
| `scripts/smoke_desktop.py` | Graphical end-to-end test with a virtual input device and real inference. |
| `src/studioEnvironment.ts` | Small desktop marker and console diagnostic helper. |
| `public/models/face_landmarker.task`, `public/models/hand_landmarker.task` | Restored, verified MediaPipe models. |
| `setup.bat`, `run.bat`, `run_dev.bat`, `build_exe.bat` | Windows setup, launch, diagnostics, and packaging. |
| `requirements-build.txt`, `packaging/motionlab.spec` | PyInstaller build inputs and standalone one-directory layout. |
| `DESKTOP_CHANGES.md` | Investigation and file inventory. |

The React layout and stylesheet, the Flask API routes, the capture logic, and the Vite configuration remain in place. `dist/`, `release/`, and `logs/` are generated directories.