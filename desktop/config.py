import os
import sys
from dataclasses import dataclass
from pathlib import Path


APP_TITLE = "MotionLab Camera Studio"
APP_ID = "MotionLab.CameraStudio"
DESKTOP_USER_AGENT = "MotionLabDesktop/1.0"
LOOPBACK = "127.0.0.1"
WINDOW_SIZE = (1360, 920)
MIN_WINDOW_SIZE = (600, 480)
LOAD_TIMEOUT_MS = 20_000
MEDIA_STOP_TIMEOUT_MS = 1500
REQUIRED_WEB_FILES = (
    "index.html",
    "motionlab.svg",
    "images/studio-preview.jpg",
    "fonts/inter.woff2",
    "fonts/manrope.woff2",
    "fonts/plex-mono.woff2",
    "models/face_landmarker.task",
    "models/hand_landmarker.task",
    "vision/vision_wasm_internal.js",
    "vision/vision_wasm_internal.wasm",
    "vision/vision_wasm_nosimd_internal.js",
    "vision/vision_wasm_nosimd_internal.wasm",
)


def user_data_dir() -> Path:
    if sys.platform == "win32":
        base = Path(os.environ.get("LOCALAPPDATA") or Path.home() / "AppData" / "Local")
        return base / "MotionLab"
    if sys.platform == "darwin":
        return Path.home() / "Library" / "Application Support" / "MotionLab"
    return Path(os.environ.get("XDG_STATE_HOME") or Path.home() / ".local" / "state") / "motionlab"


@dataclass(frozen=True)
class DesktopConfig:
    root: Path
    frozen: bool = False

    @classmethod
    def resolve(cls):
        # The PyInstaller onedir layout stores immutable resources under _internal.
        root = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parents[1]))
        return cls(root.resolve(), bool(getattr(sys, "frozen", False)))

    @property
    def build_dir(self) -> Path:
        return self.root / "dist"

    @property
    def model_dir(self) -> Path:
        return self.build_dir / "models"

    @property
    def icon_path(self) -> Path:
        return self.root / "desktop" / "assets" / "motionlab.ico"

    @property
    def log_dirs(self) -> tuple[Path, ...]:
        default = user_data_dir() / "logs"
        override = os.environ.get("MOTIONLAB_LOG_DIR")
        if override:
            return (Path(override).expanduser().resolve(), default)
        return (default,) if self.frozen else (self.root / "logs", default)

    def validate_resources(self):
        files = [self.build_dir / name for name in REQUIRED_WEB_FILES]
        missing = [path.relative_to(self.root).as_posix() for path in (*files, self.icon_path)
                   if not path.is_file() or path.stat().st_size == 0]
        if missing:
            advice = ("Extract the entire MotionLab release folder and try again." if self.frozen else
                      "Run setup.bat, or run python -m scripts.setup_models followed by npm run build.")
            raise RuntimeError(f"Required studio files are missing: {', '.join(missing)}.\n\n{advice}")

    def flask_config(self) -> dict:
        return {"BUILD_DIR": self.build_dir, "MODEL_DIR": self.model_dir}