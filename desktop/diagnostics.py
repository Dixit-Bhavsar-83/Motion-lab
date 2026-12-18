import faulthandler
import logging
import sys
import threading
from logging.handlers import RotatingFileHandler
from pathlib import Path


LOG = logging.getLogger("motionlab")


def configure_logging(directories: tuple[Path, ...], console: bool = False) -> Path:
    errors = []
    for directory in directories:
        try:
            directory.mkdir(parents=True, exist_ok=True)
            path = directory / "motionlab.log"
            file_handler = RotatingFileHandler(path, maxBytes=2_000_000, backupCount=3, encoding="utf-8")
            break
        except OSError as error:
            errors.append(f"{directory}: {error}")
    else:
        raise OSError("No writable log directory was found. " + "; ".join(errors))

    handlers = [file_handler]
    if console and sys.stderr is not None:
        handlers.append(logging.StreamHandler(sys.stderr))
    logging.basicConfig(
        level=logging.DEBUG if console else logging.INFO,
        format="%(asctime)s %(levelname)s [%(threadName)s] %(name)s: %(message)s",
        handlers=handlers,
        force=True,
    )
    logging.getLogger("werkzeug").setLevel(logging.WARNING)
    for error in errors:
        LOG.warning("Could not use preferred log directory: %s", error)
    return path


def install_exception_hooks():
    def uncaught(exc_type, exc_value, traceback):
        LOG.critical("Unhandled application exception", exc_info=(exc_type, exc_value, traceback))

    def uncaught_thread(args):
        LOG.critical("Unhandled exception in %s", args.thread.name if args.thread else "worker",
                     exc_info=(args.exc_type, args.exc_value, args.exc_traceback))

    sys.excepthook = uncaught
    threading.excepthook = uncaught_thread


def enable_native_traces(log_path: Path):
    # Keep the descriptor open independently of the rotating Python log.
    native = log_path.with_name("motionlab-native.log").open("a", encoding="utf-8")
    try:
        faulthandler.enable(file=native, all_threads=True)
    except Exception:
        native.close()
        raise
    return native