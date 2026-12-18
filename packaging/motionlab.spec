from pathlib import Path

from PyInstaller.utils.hooks import collect_data_files, collect_dynamic_libs, collect_submodules


root = Path(SPECPATH).resolve().parent
icon = root / "desktop" / "assets" / "motionlab.ico"
studio = root / "dist"
for required in (icon, studio / "index.html", studio / "models" / "face_landmarker.task", studio / "models" / "hand_landmarker.task"):
    if not required.is_file():
        raise SystemExit(f"Missing {required}. Run the MotionLab setup before packaging.")

# MediaPipe loads its native library by path; the unrelated LLM/conversion tasks are not needed.
media_data = collect_data_files("mediapipe", excludes=["**/genai/**", "**/testdata/**"])
media_binaries = collect_dynamic_libs("mediapipe")
media_imports = collect_submodules("mediapipe.tasks.python.vision")
analysis = Analysis(
    [str(root / "desktop" / "__main__.py")],
    pathex=[str(root)],
    binaries=media_binaries,
    datas=[(str(studio), "dist"), (str(icon), "desktop/assets"), *media_data],
    hiddenimports=media_imports,
    excludes=["PyQt5", "PyQt6", "PySide2", "mediapipe.tasks.python.genai.converter"],
)
pyz = PYZ(analysis.pure)
exe = EXE(
    pyz,
    analysis.scripts,
    [],
    exclude_binaries=True,
    name="MotionLab Camera Studio",
    console=False,
    icon=str(icon),
    upx=False,
)
bundle = COLLECT(exe, analysis.binaries, analysis.datas, name="MotionLab", upx=False)