import logging
from pathlib import Path

from PySide6.QtCore import QStandardPaths, Qt, QTimer, QUrl, Signal
from PySide6.QtGui import QColor, QIcon
from PySide6.QtWebEngineCore import (
    QWebEngineDownloadRequest,
    QWebEngineLoadingInfo,
    QWebEnginePage,
    QWebEnginePermission,
    QWebEngineProfile,
    QWebEngineSettings,
    QWebEngineUrlRequestInterceptor,
)
from PySide6.QtWebEngineWidgets import QWebEngineView
from PySide6.QtWidgets import (
    QFileDialog, QHBoxLayout, QLabel, QMainWindow, QMessageBox, QPushButton, QStackedWidget, QVBoxLayout, QWidget,
)
from shiboken6 import delete, isValid

from desktop.config import (
    APP_TITLE, DESKTOP_USER_AGENT, LOAD_TIMEOUT_MS, MEDIA_STOP_TIMEOUT_MS, MIN_WINDOW_SIZE, WINDOW_SIZE,
)


LOG = logging.getLogger("motionlab.window")
RELEASE_MEDIA = """(() => {
    window.dispatchEvent(new Event('motionlab:shutdown'));
    for (const element of document.querySelectorAll('video, audio')) {
        for (const track of element.srcObject?.getTracks?.() ?? []) track.stop();
        element.srcObject = null;
    }
    return true;
})()"""


def same_origin(url: QUrl, origin: QUrl) -> bool:
    return (url.scheme() == origin.scheme() and url.host() == origin.host() and url.port() == origin.port()
            and not (url.userName() or url.password()))


def trusted_resource(url: QUrl, origin: QUrl) -> bool:
    if url.scheme() == "blob":
        return same_origin(QUrl(url.toString()[5:]), origin)
    return same_origin(url, origin)


class _LocalRequests(QWebEngineUrlRequestInterceptor):
    def __init__(self, origin, parent):
        super().__init__(parent)
        self.origin = origin

    def interceptRequest(self, info):
        url = info.requestUrl()
        if not trusted_resource(url, self.origin) and url.scheme() != "data":
            info.block(True)
            LOG.warning("Blocked a non-studio web request (scheme=%s, host=%s)", url.scheme(), url.host())


class _StudioPage(QWebEnginePage):
    def __init__(self, origin, profile, parent):
        super().__init__(profile, parent)
        self.origin = origin

    def acceptNavigationRequest(self, url, navigation_type, is_main_frame):
        if same_origin(url, self.origin):
            return True
        LOG.warning("Blocked non-studio navigation (scheme=%s, host=%s)", url.scheme(), url.host())
        return False

    def createWindow(self, window_type):
        LOG.warning("Blocked a request to open a separate browser window")
        return None

    def javaScriptConsoleMessage(self, level, message, line, source):
        prefix = "[MotionLab] "
        if message.startswith(prefix):
            severity = {self.JavaScriptConsoleMessageLevel.ErrorMessageLevel: logging.ERROR,
                        self.JavaScriptConsoleMessageLevel.WarningMessageLevel: logging.WARNING}.get(level, logging.INFO)
            LOG.log(severity, "Studio: %s", message[len(prefix):])
        elif level != self.JavaScriptConsoleMessageLevel.InfoMessageLevel:
            location = QUrl(source).path() if source else "/"
            method = LOG.error if level == self.JavaScriptConsoleMessageLevel.ErrorMessageLevel else LOG.warning
            method("WebEngine console (%s:%s): %s", location, line, message[:1800])


class StudioWindow(QMainWindow):
    closed = Signal()

    def __init__(self, origin: str, icon: QIcon, log_path: Path, server_running):
        super().__init__()
        self._origin = QUrl(f"{origin}/")
        self._log_path = log_path
        self._server_running = server_running
        self._closing = False
        self._close_allowed = False
        self._disposing = False
        self._loading = False
        self._load_generation = 0
        self._was_maximized = False
        self.setWindowTitle(APP_TITLE)
        self.setWindowIcon(icon)
        self.setMinimumSize(*MIN_WINDOW_SIZE)
        self.resize(*WINDOW_SIZE)
        screen = self.screen()
        if screen is not None:
            area = screen.availableGeometry()
            self.resize(min(self.width(), max(self.minimumWidth(), area.width() - 48)),
                        min(self.height(), max(self.minimumHeight(), area.height() - 64)))
            self.move(area.center() - self.rect().center())

        self._stack = QStackedWidget(self)
        self.setCentralWidget(self._stack)
        self._status = self._create_status(icon)
        self._stack.addWidget(self._status)

        self._profile = QWebEngineProfile(self)
        self._profile.setHttpUserAgent(f"{self._profile.httpUserAgent()} {DESKTOP_USER_AGENT}")
        self._profile.setPersistentPermissionsPolicy(QWebEngineProfile.PersistentPermissionsPolicy.AskEveryTime)
        self._requests = _LocalRequests(self._origin, self._profile)
        self._profile.setUrlRequestInterceptor(self._requests)
        self._profile.downloadRequested.connect(self._save_download)

        self._view = QWebEngineView(self._stack)
        self._view.setContextMenuPolicy(Qt.ContextMenuPolicy.NoContextMenu)
        self._page = _StudioPage(self._origin, self._profile, self._view)
        self._page.setBackgroundColor(QColor("#faf9fc"))
        self._view.setPage(self._page)
        settings = self._page.settings()
        attr = QWebEngineSettings.WebAttribute
        settings.setAttribute(attr.FullScreenSupportEnabled, True)
        settings.setAttribute(attr.JavascriptCanOpenWindows, False)
        settings.setAttribute(attr.LocalContentCanAccessFileUrls, False)
        settings.setAttribute(attr.ScreenCaptureEnabled, False)
        settings.setAttribute(attr.NavigateOnDropEnabled, False)
        settings.setAttribute(attr.DnsPrefetchEnabled, False)
        self._page.permissionRequested.connect(self._camera_permission)
        self._page.fullScreenRequested.connect(self._fullscreen)
        self._page.loadingChanged.connect(self._load_status)
        self._page.loadFinished.connect(self._load_finished)
        self._page.renderProcessTerminated.connect(self._renderer_exited)
        self._stack.addWidget(self._view)

        self._load_timer = QTimer(self, singleShot=True)
        self._load_timer.timeout.connect(self._load_timed_out)
        self._server_timer = QTimer(self, interval=800)
        self._server_timer.timeout.connect(self._check_server)
        self._server_timer.start()
        self._close_timer = QTimer(self, singleShot=True)
        self._close_timer.timeout.connect(self._release_timed_out)
        self._download_dir = QStandardPaths.writableLocation(QStandardPaths.StandardLocation.DownloadLocation)
        LOG.info("Desktop window initialized (%sx%s)", self.width(), self.height())
        QTimer.singleShot(0, self.reload_studio)

    def _create_status(self, icon):
        status = QWidget(self)
        status.setStyleSheet("QWidget { background: #faf9fc; color: #211a2e; } QPushButton { padding: 6px 14px; }")
        box = QVBoxLayout(status)
        box.setContentsMargins(34, 32, 34, 32)
        box.setSpacing(9)
        box.addStretch(1)
        logo = QLabel(status)
        logo.setPixmap(icon.pixmap(48, 48))
        box.addWidget(logo, alignment=Qt.AlignmentFlag.AlignHCenter)
        self._status_title = QLabel("Opening Camera Studio", status)
        self._status_title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._status_title.setStyleSheet("font-size: 23px; font-weight: 650;")
        box.addWidget(self._status_title)
        self._status_detail = QLabel("Starting the private workspace...", status)
        self._status_detail.setTextFormat(Qt.TextFormat.PlainText)
        self._status_detail.setWordWrap(True)
        self._status_detail.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._status_detail.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        box.addWidget(self._status_detail)
        buttons = QHBoxLayout()
        buttons.addStretch(1)
        self._retry = QPushButton("Retry loading", status)
        self._retry.clicked.connect(self.reload_studio)
        self._retry.hide()
        buttons.addWidget(self._retry)
        dismiss = QPushButton("Close", status)
        dismiss.clicked.connect(self.close)
        buttons.addWidget(dismiss)
        buttons.addStretch(1)
        box.addLayout(buttons)
        box.addStretch(1)
        return status

    def reload_studio(self):
        if self._closing:
            return
        if not self._server_running():
            self._check_server()
            return
        self._load_generation += 1
        self._loading = True
        self._stack.setCurrentWidget(self._status)
        self._status_title.setText("Opening Camera Studio")
        self._status_detail.setText("Loading the local workspace...")
        self._retry.hide()
        self._load_timer.start(LOAD_TIMEOUT_MS)
        LOG.info("Loading the built React frontend")
        self._page.load(self._origin)

    def _load_status(self, info):
        if not self._closing and info.status() == QWebEngineLoadingInfo.LoadStatus.LoadFailedStatus:
            LOG.error("Frontend load failed: %s (domain %s, code %s)",
                      info.errorString(), info.errorDomain().name, info.errorCode())
            if self._loading:
                self._show_problem("The studio page could not be loaded. Try again or rebuild the frontend.")

    def _load_finished(self, ok):
        if self._closing or not self._loading:
            return
        if not ok:
            LOG.error("Frontend load did not complete")
            self._show_problem("The local studio page did not load. Try again or check setup.")
            return
        self._probe_frontend(self._load_generation)

    def _probe_frontend(self, generation):
        if self._closing or not self._loading or generation != self._load_generation:
            return

        def ready(value):
            if self._closing or not self._loading or generation != self._load_generation:
                return
            if value is True:
                self._loading = False
                self._load_timer.stop()
                self._stack.setCurrentWidget(self._view)
                self._view.setFocus()
                LOG.info("React studio mounted and visible")
            else:
                QTimer.singleShot(170, lambda: self._probe_frontend(generation))

        self._page.runJavaScript("!!document.querySelector('#root .camera-panel video')", ready)

    def _load_timed_out(self):
        LOG.error("Timed out waiting for the React studio to mount")
        self._show_problem("The interface did not start in time. Run setup.bat to rebuild it, or try loading again.")

    def _check_server(self):
        if not self._closing and not self._server_running():
            self._server_timer.stop()
            LOG.error("The local Flask service is no longer running")
            if self._page is not None:
                self._page.runJavaScript(RELEASE_MEDIA)
            self._show_problem("The local service stopped. Close MotionLab and start it again.", retry=False)

    def _renderer_exited(self, status, code):
        if not self._closing:
            LOG.error("Qt WebEngine renderer exited (%s, code %s)", status.name, code)
            self._show_problem("The embedded renderer stopped. Retry loading or see run.md for graphics troubleshooting.")

    def _show_problem(self, detail, retry=True):
        self._loading = False
        self._load_timer.stop()
        if self.isFullScreen():
            self._restore_window()
        self._status_title.setText("Couldn't open Camera Studio")
        self._status_detail.setText(f"{detail}\n\nDiagnostics: {self._log_path}")
        self._retry.setVisible(retry)
        self._stack.setCurrentWidget(self._status)

    def _camera_permission(self, permission):
        kind = permission.permissionType()
        if (self._closing or not same_origin(permission.origin(), self._origin)
                or kind != QWebEnginePermission.PermissionType.MediaVideoCapture):
            permission.deny()
            LOG.warning("Blocked web permission: %s", kind.name)
            return
        LOG.info("Camera permission requested by the local studio")
        result = QMessageBox.question(
            self, "Camera access",
            "Allow MotionLab to use your camera? Tracking and photos stay on this computer. No microphone is used.",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if not permission.isValid():
            LOG.warning("Camera permission request expired before it could be answered")
            return
        if result == QMessageBox.StandardButton.Yes and not self._closing:
            permission.grant()
            LOG.info("Camera permission granted")
        else:
            permission.deny()
            if not self._closing:
                # Qt caches media decisions within the current frame, including a denial.
                permission.reset()
                self._page.runJavaScript("window.dispatchEvent(new Event('motionlab:camera-denied'))")
            LOG.info("Camera permission denied")

    def _fullscreen(self, request):
        if self._closing or not same_origin(request.origin(), self._origin):
            request.reject()
            return
        request.accept()
        if request.toggleOn():
            self._was_maximized = self.isMaximized()
            self.showFullScreen()
        else:
            self._restore_window()

    def _restore_window(self):
        if self._was_maximized:
            self.showMaximized()
        else:
            self.showNormal()

    def _save_download(self, request):
        if self._closing or request.page() != self._page or not trusted_resource(request.url(), self._origin):
            LOG.warning("Rejected a download from an untrusted or closed page")
            request.cancel()
            return
        suggested = Path(request.suggestedFileName().replace("\\", "/")).name or "motionlab-download"
        destination = Path(self._download_dir or Path.home()) / suggested
        path, _ = QFileDialog.getSaveFileName(self, "Save from MotionLab", str(destination), "All files (*)")
        if not path or self._closing:
            request.cancel()
            return
        chosen = Path(path)
        if not chosen.suffix and destination.suffix:
            chosen = chosen.with_suffix(destination.suffix)
            if chosen.exists() and QMessageBox.question(
                self, "Replace existing file?", f"Replace {chosen.name}?",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No, QMessageBox.StandardButton.No,
            ) != QMessageBox.StandardButton.Yes:
                request.cancel()
                return
        self._download_dir = str(chosen.parent)
        request.setDownloadDirectory(self._download_dir)
        request.setDownloadFileName(chosen.name)
        request.isFinishedChanged.connect(lambda: self._download_finished(request))
        request.accept()

    def _download_finished(self, request):
        if not request.isFinished():
            return
        state = request.state()
        phases = QWebEngineDownloadRequest.DownloadState
        if state == phases.DownloadCompleted:
            LOG.info("Studio download completed")
        elif state == phases.DownloadInterrupted:
            reason = request.interruptReasonString()
            LOG.error("Studio download interrupted: %s", reason)
            if not self._closing:
                QMessageBox.warning(self, "Couldn't save file", reason or "Try another destination.")

    def closeEvent(self, event):
        if self._close_allowed:
            super().closeEvent(event)
            self.closed.emit()
            return
        event.ignore()
        if self._closing:
            return
        self._closing = True
        self._load_timer.stop()
        self._server_timer.stop()
        LOG.info("Desktop window closing; requesting camera and webview release")
        self.setEnabled(False)
        self._close_timer.start(MEDIA_STOP_TIMEOUT_MS)
        self._page.runJavaScript(RELEASE_MEDIA, self._media_released)

    def _media_released(self, result):
        if self._disposing:
            return
        if result is True:
            LOG.info("Studio acknowledged camera release")
        else:
            LOG.warning("Studio did not acknowledge camera release; disposing the webview")
        QTimer.singleShot(0, self._dispose_webview)

    def _release_timed_out(self):
        LOG.warning("Camera release acknowledgement timed out; disposing the webview")
        self._dispose_webview()

    def _dispose_webview(self):
        if self._disposing:
            return
        self._disposing = True
        self._close_timer.stop()
        self._view.destroyed.connect(lambda: QTimer.singleShot(0, self._finish_close))
        self._stack.removeWidget(self._view)
        self._view.hide()
        self._view.deleteLater()

    def _finish_close(self):
        self._view = self._page = None
        self._close_allowed = True
        LOG.info("Webview disposed")
        self.close()

    def dispose_after_event_loop(self):
        # Backstop for an OS session end or an exception outside the normal close path.
        self._closing = self._disposing = True
        if self._view is not None and isValid(self._view):
            LOG.warning("Disposing the webview after the Qt event loop exited")
            delete(self._view)
        self._view = self._page = None
        if isValid(self._profile):
            delete(self._profile)