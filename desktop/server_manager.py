import json
import logging
from http.client import HTTPConnection, HTTPException
from threading import Condition, Event, Thread
from time import monotonic, sleep

from werkzeug.serving import WSGIRequestHandler, make_server

from desktop.config import LOOPBACK


LOG = logging.getLogger("motionlab.server")


class _LocalRequestHandler(WSGIRequestHandler):
    timeout = 10


class _RequestDrain:
    def __init__(self, app):
        self.app = app
        self.condition = Condition()
        self.accepting = True
        self.active = 0

    def __call__(self, environ, start_response):
        with self.condition:
            accepting = self.accepting
            if accepting:
                self.active += 1
        if not accepting:
            start_response("503 Service Unavailable", [("Content-Type", "text/plain")])
            yield b"MotionLab is shutting down."
            return
        try:
            response = self.app(environ, start_response)
            try:
                yield from response
            finally:
                if hasattr(response, "close"):
                    response.close()
        finally:
            with self.condition:
                self.active -= 1
                self.condition.notify_all()

    def stop_accepting(self):
        with self.condition:
            self.accepting = False

    def wait(self, timeout):
        with self.condition:
            return self.condition.wait_for(lambda: self.active == 0, timeout)


class ServerManager:
    """Own a non-daemon HTTP server and drain requests before closing its trackers."""

    def __init__(self, app_factory, port: int = 0):
        self._factory = app_factory
        self._port = port
        self._drain = None
        self._thread = None
        self._server = None
        self._closing = Event()

    @property
    def is_running(self) -> bool:
        return bool(self._thread and self._thread.is_alive() and not self._closing.is_set())

    def start(self, timeout: float = 5.0) -> str:
        if self._server is not None:
            raise RuntimeError("The local service is already started.")
        self._closing.clear()
        drain = _RequestDrain(self._factory())
        try:
            # Port zero reserves a free port atomically; there is no probe/bind race.
            server = make_server(LOOPBACK, self._port, drain, threaded=True, request_handler=_LocalRequestHandler)
        except (SystemExit, OSError) as error:
            binding = f"port {self._port}" if self._port else "a private loopback port"
            raise RuntimeError(f"MotionLab could not bind {binding}. Check for port or firewall conflicts.") from error

        self._server, self._drain = server, drain
        self._thread = Thread(target=self._serve, args=(server,), name="motionlab-http", daemon=False)
        origin = f"http://{LOOPBACK}:{server.server_port}"
        try:
            self._thread.start()
            self._wait_ready(server.server_port, timeout)
        except BaseException:
            self.stop()
            raise
        LOG.info("Flask ready on loopback (%s)", origin)
        return origin

    def _serve(self, server):
        try:
            server.serve_forever(poll_interval=0.1)
        except Exception:
            LOG.exception("Flask serving loop failed")
        else:
            if not self._closing.is_set():
                LOG.error("Flask serving loop stopped unexpectedly")

    def _wait_ready(self, port, timeout):
        deadline = monotonic() + timeout
        last_error = None
        while self.is_running and monotonic() < deadline:
            connection = HTTPConnection(LOOPBACK, port, timeout=0.5)
            try:
                connection.request("GET", "/api/health")
                response = connection.getresponse()
                if response.status == 200:
                    data = json.loads(response.read(4096))
                    if data.get("engine") == "motionlab-python" and data.get("ready") is True:
                        return
                    raise RuntimeError("The local service started, but its MediaPipe models are unavailable.")
                last_error = RuntimeError(f"Health check returned HTTP {response.status}.")
            except (OSError, HTTPException, ValueError) as error:
                last_error = error
            finally:
                connection.close()
            sleep(0.05)
        raise RuntimeError("The MotionLab local service did not become ready.") from last_error

    def stop(self) -> bool:
        if self._server is None:
            return True
        LOG.info("Flask shutdown requested")
        server, drain, thread = self._server, self._drain, self._thread
        self._closing.set()
        drain.stop_accepting()
        try:
            if thread.is_alive():
                server.shutdown()
            if thread.ident is not None:
                thread.join()
        finally:
            server.server_close()
            self._server = self._drain = self._thread = None

        drained = drain.wait(5.0)
        if not drained:
            LOG.error("Timed out waiting for an in-flight local request during shutdown")
        release = drain.app.extensions.get("motionlab.close_sessions")
        released = release(timeout=1.0) if release else True
        LOG.info("Flask stopped; listening socket closed%s", "" if drained and released else " (see shutdown errors)")
        return drained and released