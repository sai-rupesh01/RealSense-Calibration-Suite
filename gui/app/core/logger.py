"""Centralized logging.

Every module grabs a logger via ``get_logger(__name__)``. A single
``QueueHandler`` mirrors all records into a thread-safe queue that the Debug
window drains, so anything logged anywhere shows up in the GUI's log panel.
Subprocess output (IMU script, shell) is fed in through ``log_external``.
"""
import logging
import queue
import sys

# Records destined for the GUI live here until the Debug window drains them.
LOG_QUEUE: "queue.Queue[str]" = queue.Queue(maxsize=10000)

_FMT = "%(asctime)s  %(levelname)-7s %(name)s: %(message)s"
_DATEFMT = "%H:%M:%S"


class _QueueHandler(logging.Handler):
    """Push formatted records onto LOG_QUEUE without ever blocking."""

    def emit(self, record: logging.LogRecord) -> None:
        try:
            msg = self.format(record)
            LOG_QUEUE.put_nowait(msg)
        except queue.Full:
            pass  # GUI fell behind; drop rather than stall the app
        except Exception:
            self.handleError(record)


_configured = False


def configure(level: int = logging.INFO) -> None:
    global _configured
    if _configured:
        return
    root = logging.getLogger("rscal")
    root.setLevel(level)
    root.propagate = False

    fmt = logging.Formatter(_FMT, _DATEFMT)

    console = logging.StreamHandler(sys.stdout)
    console.setFormatter(fmt)
    root.addHandler(console)

    gui = _QueueHandler()
    gui.setFormatter(fmt)
    root.addHandler(gui)

    _configured = True


def get_logger(name: str) -> logging.Logger:
    configure()
    # Namespace everything under "rscal" so a single parent controls levels.
    short = name.split(".")[-1]
    return logging.getLogger(f"rscal.{short}")


def log_external(line: str) -> None:
    """Mirror raw output from a subprocess straight into the GUI log."""
    try:
        LOG_QUEUE.put_nowait(line.rstrip("\n"))
    except queue.Full:
        pass
