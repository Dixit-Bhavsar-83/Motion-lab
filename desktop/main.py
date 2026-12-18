import argparse
import ctypes
import faulthandler
import logging
import os
import platform
import signal
import sys

from desktop.config import APP_ID, APP_TITLE, DesktopConfig
from desktop.diagnostics import LOG, configure_logging, enable_native_traces, install_exception_hooks


def _system_error(message):
    if sys.platform == "win32":
        ctypes.windll.user32.MessageBoxW(None, message, APP_TITLE, 0x00000010)
    elif sys.stderr is not None:
        print(f"{APP_TITLE}: {message}", file=sys.stderr)


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Open the MotionLab native desktop window.")
    parser.add_argument("--diagnostics", action="store_true", help="Also show diagnostic logs in the terminal")
    parser.add_argument("--check", action="store_true", help="Validate resources and imports without opening a window")
    parser.add_argument("--software-rendering", action="store_true", help="Use software rendering to troubleshoot graphics drivers")
    args = parser.parse_args(argv)
    config = DesktopConfig.resolve()
    app = window = server = native_log = log_path = None
    handlers = {}
    result = 1

    try:
        log_path = configure_logging(config.log_dirs, console=args.diagnostics or args.check)
        install_exception_hooks()
        LOG.info("Application startup: Python %s, %s, frozen=%s", platform.python_version(), platform.platform(), config.frozen)
        try:
            native_log = enable_native_traces(log_path)
        except (OSError, RuntimeError):
            LOG.exception("Could not enable native crash diagnostics")

        if args.software_rendering:
            os.environ.setdefault("QT_OPENGL", "software")
            previous = os.environ.get("QTWEBENGINE_CHROMIUM_FLAGS", "")
            os.environ["QTWEBENGINE_CHROMIUM_FLAGS"] = f"{previous} --disable-gpu".strip()

        from PySide6.QtCore import QtMsgType, qInstallMessageHandler, qVersion
        from PySide6.QtGui import QIcon
        from PySide6.QtWidgets import QApplication, QMessageBox
        from desktop.window import StudioWindow

        def qt_message(kind, _context, message):
            levels = {QtMsgType.QtDebugMsg: logging.DEBUG, QtMsgType.QtInfoMsg: logging.INFO,
                      QtMsgType.QtWarningMsg: logging.WARNING, QtMsgType.QtCriticalMsg: logging.ERROR,
                      QtMsgType.QtFatalMsg: logging.CRITICAL}
            LOG.log(levels.get(kind, logging.WARNING), "Qt: %s", message)
            if kind == QtMsgType.QtFatalMsg and sys.platform == "win32":
                _system_error(f"The desktop runtime could not continue.\n\n{message}\n\nDiagnostics: {log_path}")

        qInstallMessageHandler(qt_message)
        if not args.check:
            if sys.platform == "win32":
                code = ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(APP_ID)
                if code:
                    LOG.warning("Could not set the Windows taskbar application ID (code %s)", code)
            app = QApplication([APP_TITLE])
            app.setApplicationName(APP_TITLE)
            app.setOrganizationName("MotionLab")
            app.setQuitOnLastWindowClosed(False)
            LOG.info("Qt %s initialized", qVersion())

        config.validate_resources()
        from backend.server import create_app
        from desktop.server_manager import ServerManager

        if args.check:
            LOG.info("Dependency imports and studio assets verified (Qt %s)", qVersion())
            result = 0
        else:
            icon = QIcon(str(config.icon_path))
            if icon.isNull():
                raise RuntimeError("The MotionLab application icon could not be read.")
            app.setWindowIcon(icon)
            server = ServerManager(lambda: create_app(config.flask_config()))
            origin = server.start()
            window = StudioWindow(origin, icon, log_path, lambda: server.is_running)
            window.closed.connect(app.quit)
            for signum in (signal.SIGINT, signal.SIGTERM):
                handlers[signum] = signal.signal(signum, lambda *_: window.close())
            window.show()
            LOG.info("Entering the Qt event loop")
            result = app.exec()
    except (Exception, KeyboardInterrupt):
        error = sys.exc_info()[1]
        if log_path:
            LOG.exception("Application could not start or continue")
        advice = ("Extract the full release and see run.md for runtime requirements." if config.frozen else
                  "Run setup.bat or see run.md for dependency and build instructions.")
        message = f"MotionLab could not start or continue.\n\n{error}\n\n{advice}"
        if log_path:
            message += f"\n\nDiagnostics: {log_path}"
        if app is not None:
            QMessageBox.critical(window, APP_TITLE, message)
        elif args.check and sys.stderr is not None:
            print(message, file=sys.stderr)
        else:
            _system_error(message)
    finally:
        for signum, prior in handlers.items():
            signal.signal(signum, prior)
        try:
            if window is not None:
                window.dispose_after_event_loop()
        except Exception:
            LOG.exception("Desktop webview cleanup failed")
            result = 1
        try:
            if server is not None and not server.stop():
                result = 1
        except Exception:
            LOG.exception("Local server cleanup failed")
            result = 1
        if log_path:
            LOG.info("Application shutdown complete (exit code %s)", result)
        if native_log is not None:
            faulthandler.disable()
            native_log.close()
    return result


if __name__ == "__main__":
    raise SystemExit(main())