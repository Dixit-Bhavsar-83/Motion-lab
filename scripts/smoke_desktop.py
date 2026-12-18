"""Exercise a real Qt studio and MediaPipe using a scripted virtual camera input."""

import argparse
import json
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from time import monotonic
from urllib.request import urlopen
from zipfile import ZipFile

from desktop.config import DesktopConfig
from desktop.diagnostics import configure_logging


def camera_fixture(source, target):
    from PIL import Image, ImageChops

    with Image.open(source) as asset:
        image = asset.convert("RGB").resize((640, 360))
    parts = []
    for shift in (0, 1, 2, 3, 2, 1):
        y, u, v = ImageChops.offset(image, shift, 0).convert("YCbCr").split()
        parts.append(y.tobytes() + u.resize((320, 180)).tobytes() + v.resize((320, 180)).tobytes())
    with target.open("wb") as file:
        file.write(b"YUV4MPEG2 W640 H360 F30:1 Ip A1:1 C420jpeg\n")
        for index in range(30):
            file.write(b"FRAME\n" + parts[index % len(parts)])


def smoke(directory: Path):
    config = DesktopConfig.resolve()
    config.validate_resources()
    log = configure_logging((directory,), console=True)
    input_file = directory / "camera.y4m"
    camera_fixture(config.build_dir / "images" / "studio-preview.jpg", input_file)

    from PIL import Image
    from PySide6.QtCore import QPoint, Qt, QTimer
    from PySide6.QtGui import QIcon
    from PySide6.QtTest import QTest
    from PySide6.QtWidgets import QApplication, QFileDialog, QMessageBox
    from backend.server import create_app
    from desktop.server_manager import ServerManager
    from desktop.window import StudioWindow

    QApplication.setAttribute(Qt.ApplicationAttribute.AA_DontUseNativeDialogs)
    app = QApplication(["MotionLab smoke", "--webEngineArgs", "--use-fake-device-for-media-stream",
                        f"--use-file-for-fake-video-capture={input_file}"])
    app.setQuitOnLastWindowClosed(False)
    manager = ServerManager(lambda: create_app(config.flask_config()))
    origin = manager.start()
    studio = StudioWindow(origin, QIcon(str(config.icon_path)), log, lambda: manager.is_running)
    studio.show()

    def wait_for(predicate, description, timeout=18):
        deadline = monotonic() + timeout
        while monotonic() < deadline:
            if predicate():
                return
            QTest.qWait(35)
        raise AssertionError(f"Timed out: {description}. See {log}.")

    def js(source):
        result = []
        studio._page.runJavaScript(source, result.append)
        wait_for(lambda: len(result) == 1, "WebEngine JavaScript response", 4)
        return result[0]

    def click(expression, gesture=False):
        if not gesture:
            assert js(f"""(() => {{
                const button = {expression};
                if (!button || button.disabled) return false;
                button.click();
                return true;
            }})()"""), expression
            return
        QTest.qWait(150)
        position = json.loads(js(f"""JSON.stringify((() => {{
            const button = {expression};
            if (!button || button.disabled) return null;
            button.scrollIntoView({{block: 'center'}});
            const box = button.getBoundingClientRect();
            return [Math.round(box.x+box.width/2), Math.round(box.y+box.height/2)];
        }})())"""))
        assert position, expression
        target = studio._view.focusProxy() or studio._view
        QTest.mouseClick(target, Qt.MouseButton.LeftButton, pos=QPoint(*position))

    def button(text):
        return f"[...document.querySelectorAll('button')].find(b => b.textContent.trim() === {json.dumps(text)})"

    allow_camera = False

    def dialogs():
        active = app.activeModalWidget()
        if isinstance(active, QMessageBox) and active.windowTitle() == "Camera access":
            active.button(QMessageBox.StandardButton.Yes if allow_camera else QMessageBox.StandardButton.No).click()
        elif isinstance(active, QFileDialog):
            name = Path(active.selectedFiles()[0]).name
            active.setDirectory(str(directory))
            active.selectFile(name)
            active.accept()

    modal_actions = QTimer(interval=100)
    modal_actions.timeout.connect(dialogs)
    modal_actions.start()
    try:
        wait_for(lambda: studio._stack.currentWidget() == studio._view, "React mount")
        assert studio.windowTitle() == "MotionLab Camera Studio" and studio.isVisible()
        assert js("document.querySelector('h1').textContent") == "Camera Studio"
        assert js("navigator.userAgent.includes('MotionLabDesktop/') && !document.querySelector('video').srcObject")
        studio.resize(1080, 740)
        assert studio.width() == 1080
        studio.showMaximized()
        wait_for(studio.isMaximized, "maximize")
        studio.showMinimized()
        wait_for(studio.isMinimized, "minimize without exiting")
        with urlopen(f"{origin}/api/health", timeout=2) as response:
            assert json.load(response)["ready"]
        studio.showNormal()
        studio.activateWindow()
        QTest.qWait(300)
        click("document.querySelector('[aria-label=\"Expand preview\"]')", gesture=True)
        wait_for(lambda: studio.isFullScreen() and js("!!document.fullscreenElement"), "native fullscreen")
        click("document.querySelector('[aria-label=\"Exit fullscreen\"]')", gesture=True)
        wait_for(lambda: not studio.isFullScreen(), "restore from fullscreen")

        click(button("Start camera"))
        wait_for(lambda: js("document.querySelector('.camera-error')?.textContent.includes('denied')"), "permission denial")
        allow_camera = True
        click(button("Start camera"))
        wait_for(lambda: js("document.querySelector('.engine-readout dd')?.textContent === 'Local Python'"), "Python inference")
        wait_for(lambda: js("document.querySelector('.status-list dd').textContent.match(/Detected|Moving/) != null && document.querySelectorAll('.status-list dd')[1].textContent.includes('1 hand')"), "face and hand detections")
        wait_for(lambda: js("document.querySelectorAll('.gallery-photo').length === 5"), "automatic five-photo burst")

        click("document.querySelector('.gallery-photo')")
        wait_for(lambda: js("!!document.querySelector('.photo-dialog[open] img')"), "gallery photo preview")
        click(button("Download photo"), gesture=True)
        wait_for(lambda: any(directory.glob("motionlab-*-01.jpg")), "save JPEG via native dialog")
        with Image.open(next(directory.glob("motionlab-*-01.jpg"))) as jpeg:
            jpeg.verify()
        click("document.querySelector('.photo-dialog .dialog-close')")
        click(button("Download all"), gesture=True)
        wait_for(lambda: any(directory.glob("motionlab-*.zip")), "save ZIP via native dialog")
        with ZipFile(next(directory.glob("motionlab-*.zip"))) as archive:
            assert archive.testzip() is None and len(archive.namelist()) == 5
            for name in archive.namelist():
                with Image.open(BytesIO(archive.read(name))) as jpeg:
                    jpeg.verify()

        click("document.querySelector('[aria-label=\"Clear gallery\"]')")
        click(button("Clear photos"))
        QTest.qWait(950)
        assert js("document.querySelectorAll('.gallery-photo').length") == 0
        click(button("Capture 5 photos"))
        wait_for(lambda: js("document.querySelectorAll('.gallery-photo').length === 5"), "manual five-photo burst")

        click(button("Stop camera"))
        wait_for(lambda: js("!document.querySelector('video').srcObject"), "Stop camera")
        click(button("Start camera"))
        wait_for(lambda: js("document.querySelector('.engine-readout dd')?.textContent === 'Local Python'"), "camera restart")
        assert js("""(() => {
            const track = document.querySelector('video').srcObject.getVideoTracks()[0];
            window.addEventListener('motionlab:shutdown', () => {
                console.info('[MotionLab] Smoke camera track at close: ' + track.readyState);
            }, {once: true});
            return track.readyState === 'live';
        })()""")
        studio.close()
        wait_for(lambda: not studio.isVisible(), "native window close")
        assert manager.is_running, "Server must outlive WebEngine cleanup"
    finally:
        modal_actions.stop()
        studio.dispose_after_event_loop()
        clean = manager.stop()
    assert clean
    text = log.read_text(encoding="utf-8")
    for marker in ("Camera permission denied", "Camera stream released", "Smoke camera track at close: ended",
                   "MediaPipe face tracker ready", "MediaPipe hand tracker ready", "Flask stopped"):
        assert marker in text, marker
    print("Desktop smoke passed: Qt lifecycle, camera permission, real landmarks, both bursts, JPEG/ZIP saves, and camera release.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, help="Keep smoke-test captures and logs in this empty directory")
    args = parser.parse_args()
    if args.output:
        directory = args.output.resolve()
        directory.mkdir(parents=True, exist_ok=True)
        if any(directory.iterdir()):
            parser.error("--output must be an empty directory")
        smoke(directory)
    else:
        with TemporaryDirectory(prefix="motionlab-smoke-") as directory:
            smoke(Path(directory))


if __name__ == "__main__":
    main()