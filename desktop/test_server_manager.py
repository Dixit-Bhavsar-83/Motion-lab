import contextlib
import io
import json
import socket
import threading
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.error import URLError
from urllib.request import urlopen

from backend.server import create_app
from desktop.config import DesktopConfig
from desktop.server_manager import ServerManager


class ServerManagerTest(unittest.TestCase):
    def test_runnable_loopback_and_restart(self):
        manager = ServerManager(create_app)
        self.addCleanup(manager.stop)
        for _ in range(2):
            origin = manager.start()
            self.assertTrue(manager.is_running)
            with urlopen(f"{origin}/api/health", timeout=2) as response:
                self.assertTrue(json.load(response)["ready"])
            self.assertTrue(manager.stop())
            self.assertFalse(manager.is_running)
            with self.assertRaises(URLError):
                urlopen(f"{origin}/api/health", timeout=1)

    def test_fixed_port_failure_does_not_exit_host_process(self):
        with contextlib.closing(socket.socket()) as occupied:
            occupied.bind(("127.0.0.1", 0))
            occupied.listen()
            port = occupied.getsockname()[1]
            with contextlib.redirect_stderr(io.StringIO()):
                with self.assertRaisesRegex(RuntimeError, f"could not bind port {port}"):
                    ServerManager(create_app, port).start()
            alternate = ServerManager(create_app)
            self.addCleanup(alternate.stop)
            self.assertNotEqual(alternate.start().rsplit(":", 1)[1], str(port))

    def test_shutdown_drains_requests_before_closing_trackers(self):
        app = create_app()
        phases = []
        received = []
        entered = threading.Event()
        finish = threading.Event()
        close = app.extensions["motionlab.close_sessions"]

        @app.get("/test-drain")
        def slow_request():
            entered.set()
            finish.wait(3)
            phases.append("response")
            return "finished"

        def close_sessions(timeout):
            phases.append("shutdown")
            return close(timeout)

        def pull_response():
            with urlopen(f"{origin}/test-drain", timeout=4) as response:
                received.append(response.read())

        app.extensions["motionlab.close_sessions"] = close_sessions
        manager = ServerManager(lambda: app)
        self.addCleanup(manager.stop)
        origin = manager.start()
        reader = threading.Thread(target=pull_response)
        reader.start()
        try:
            self.assertTrue(entered.wait(2))
            release = threading.Timer(0.25, finish.set)
            release.start()
            self.assertTrue(manager.stop())
            release.join()
        finally:
            finish.set()
            reader.join(4)
        self.assertEqual(phases, ["response", "shutdown"])
        self.assertEqual(received, [b"finished"])

    def test_missing_resources_and_unhealthy_server(self):
        with TemporaryDirectory() as temp:
            config = DesktopConfig(Path(temp))
            with self.assertRaisesRegex(RuntimeError, "dist/index.html"):
                config.validate_resources()
            manager = ServerManager(lambda: create_app(config.flask_config()))
            with self.assertRaisesRegex(RuntimeError, "models are unavailable"):
                manager.start()
            self.assertFalse(manager.is_running)
            self.assertTrue(manager.stop())


if __name__ == "__main__":
    unittest.main()