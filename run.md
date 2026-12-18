# Run MotionLab Camera Studio

## Windows From Source

Use Windows 10/11 x64, a webcam, 64-bit Python 3.11 (recommended), and Node.js 20.19+ on the 20.x line or 22.12+ to build from source. Setup also accepts 64-bit Python 3.10 or 3.12 with compatible wheels.

1. Double-click **`setup.bat`** once. It creates `.venv`, installs Python and npm dependencies, verifies or restores the official MediaPipe model files, and builds `dist/` with `npm run build`.
2. Double-click **`run.bat`**. It opens **MotionLab Camera Studio** in its own resizable window and keeps the launcher attached until the window closes. Node.js is not used at launch time.
3. Choose **Start camera**, allow the native camera prompt, and verify **Local Python** under Detection status. With Auto capture on, hold your face steady until the gallery reaches **5 / 5**. To make a manual set, clear the gallery or turn Auto capture off, then select **Capture 5 photos**.
4. Use the photo preview or **Download all** to save files. Close the window normally; the webcam, renderer, and private Flask service are released as part of shutdown.

Run **`run_dev.bat`** for the same window with terminal diagnostics. From PowerShell, use `./run_dev.bat --software-rendering` to try software rendering when troubleshooting graphics. To check Python imports and the built assets without opening a window, run `.\.venv\Scripts\python.exe -m desktop --check`.

## Windows Release Build

On a Windows x64 build machine with the source prerequisites, run **`build_exe.bat`**. It builds the frontend and runs PyInstaller with [packaging/motionlab.spec](packaging/motionlab.spec). The output is **`release\MotionLab\MotionLab Camera Studio.exe`**. Distribute the **entire `release\MotionLab` folder**, including `_internal`, not the EXE by itself.

The windowed EXE uses Qt's bundled renderer helpers, the built React UI, MediaPipe's native libraries, and the local models, WebAssembly, fonts, and icon. It does not need Python, Node.js, or a browser installed on the target PC. Launch it once on a clean Windows x64 machine before distributing it. If Windows reports a missing MSVC runtime DLL, install the current [Microsoft Visual C++ Redistributable x64](https://learn.microsoft.com/en-us/cpp/windows/latest-supported-vc-redist). The build is not code-signed by these scripts.

## macOS And Linux Development

With a supported desktop session and MediaPipe/PySide6 wheels, run from the project folder:

```sh
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements.txt
python -m scripts.setup_models
npm ci
npm run build
python -m desktop --diagnostics
```

Minimal Debian/Ubuntu installations also need the Qt XCB, OpenGL/EGL, and Chromium runtime libraries. Examples include `python3-venv`, `libxcb-cursor0`, `libxcb-shape0`, `libxkbcommon-x11-0`, `libgl1`, `libegl1`, `libgles2`, `libnss3`, and `libgbm1`. Run as a normal desktop user, not as root.

## Logs And Troubleshooting

- **Window does not open:** Run `run_dev.bat` before rerunning setup. Source reads assets from the project directory, not the current terminal directory. The EXE reads assets from its bundled `_internal` directory. If the error names a missing build or model, run `setup.bat` (source) or re-extract the full release (EXE).
- **A terminal prints a localhost URL:** `python -m backend.server` is the legacy web-development entry point, not the desktop launcher. Use `run.bat` or `python -m desktop`. The native launcher binds a free loopback port, not a fixed 8000, and opens the embedded page itself.
- **Console disappears or returns immediately:** In the old CLI, an occupied port caused exit code 1. With the desktop launcher, open `run_dev.bat` and inspect the startup trace. For missing DLLs, check the MSVC runtime, dependency install, and that antivirus did not remove a bundled Qt helper.
- **Blank window or renderer stops:** Choose **Retry loading**. For source, verify `npm run build` completed. For packaged use, verify `_internal` is intact. Update the graphics driver or try `run_dev.bat --software-rendering`. Qt's Chromium sandbox is not disabled by the application.
- **Camera denied, missing, or busy:** In Windows Settings under **Privacy & security > Camera**, turn on **Camera access** and **Let desktop apps access your camera**. Close other camera apps and retry. If a denied permission is still cached in the viewer, close and reopen MotionLab. The app does not open a second OpenCV camera stream.
- **Tracking or auto capture does not start:** Enable Face tracking and Auto capture (or choose manual capture). Use even light and keep the full face in frame. **In browser** means the local tracker failed or was unavailable and the offline browser engine took over. Check the log for the Python/MediaPipe failure.
- **Photos not written:** Choose a writable folder in the native save dialog. The gallery is held in memory; it is not a permanent photo folder.

Source logs are under **`logs/motionlab.log`**; packaged Windows logs go to **`%LOCALAPPDATA%\MotionLab\logs\motionlab.log`**. The source launcher falls back to the per-user path if the project directory is read-only. `MOTIONLAB_LOG_DIR` can override the log directory. Fatal native traces, when available, are in `motionlab-native.log` next to the rotating application log. Camera frames, landmarks, and photo contents are not logged.

## Optional Web Development

The React website still works independently. Use `python -m scripts.setup_models`, `npm ci`, and `npm run dev` for the Vite UI with in-browser inference. To test the separate browser site with Python, build it and run `python -m backend.server --port 8000`, then open the printed address. Only this developer mode uses a fixed port; choose another with `--port` if needed. A hosted browser-only copy needs HTTPS for camera access.

## Verification

From an activated environment after setup:

```sh
npm run build
npx tsc --noEmit
python -m scripts.setup_models --check
python -m desktop --check
python -m unittest backend.test_server desktop.test_server_manager
python -m scripts.smoke_desktop
```

The desktop smoke test opens real Qt widgets and the actual studio, using Chromium's virtual camera with the bundled synthetic image as its input. It runs the actual Python models and exercises permissions, auto/manual capture, saving, and camera release. It requires a graphical session; use `xvfb-run -a` on Linux when running it in a headless test environment. For a hardware acceptance test, repeat the [Windows launch workflow](#windows-from-source) using a real webcam, close and reopen the app, and confirm the webcam is no longer held by MotionLab.