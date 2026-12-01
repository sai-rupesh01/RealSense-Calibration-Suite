"""Generic PTY-backed command runner.

Runs an arbitrary argv, streams output line-by-line to a callback, and reports
completion. Used by the ROS calibration modules (Allan, Kalibr) which shell out
via ``docker exec``. A PTY is used so child processes line-buffer and flush
their output live instead of block-buffering until exit.

This is the non-interactive cousin of core/imu.py (which additionally answers
prompts). Keeping them separate avoids entangling the IMU prompt logic.
"""
from __future__ import annotations

import os
import pty
import select
import signal
import subprocess
import threading
from typing import Callable, List, Optional

from app.core.logger import get_logger, log_external

log = get_logger(__name__)


class ProcessRunner:
    def __init__(self):
        self._proc: Optional[subprocess.Popen] = None
        self._stop = threading.Event()
        self._thread: Optional[threading.Thread] = None

    def run(
        self,
        argv: List[str],
        on_line: Callable[[str], None] = lambda s: None,
        on_done: Callable[[bool, int], None] = lambda ok, code: None,
        cwd: Optional[str] = None,
        mirror_to_log: bool = True,
    ) -> None:
        """Start ``argv`` on a background thread. ``on_done(success, code)``
        fires exactly once."""
        self._stop.clear()
        self._thread = threading.Thread(
            target=self._worker, args=(argv, on_line, on_done, cwd, mirror_to_log),
            daemon=True,
        )
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        p = self._proc
        if p and p.poll() is None:
            try:
                os.killpg(os.getpgid(p.pid), signal.SIGINT)
            except Exception:
                pass

    def is_running(self) -> bool:
        return self._proc is not None and self._proc.poll() is None

    # ----------------------------------------------------------------------
    def _worker(self, argv, on_line, on_done, cwd, mirror_to_log):
        master, slave = pty.openpty()
        code = -1
        try:
            log.info("exec: %s", " ".join(argv))
            self._proc = subprocess.Popen(
                argv, stdin=slave, stdout=slave, stderr=slave,
                close_fds=True, preexec_fn=os.setsid, cwd=cwd,
            )
            os.close(slave)
            buf = ""
            while not self._stop.is_set():
                if self._proc.poll() is not None and not self._readable(master):
                    break
                if not self._readable(master, 0.2):
                    continue
                try:
                    chunk = os.read(master, 4096)
                except OSError:
                    break
                if not chunk:
                    break
                buf += chunk.decode("utf-8", errors="replace")
                while True:
                    nl = min([p for p in (buf.find("\n"), buf.find("\r")) if p != -1],
                             default=-1)
                    if nl == -1:
                        break
                    line, buf = buf[:nl], buf[nl + 1:]
                    if line:
                        if mirror_to_log:
                            log_external(line)
                        try:
                            on_line(line)
                        except Exception:
                            pass
            if buf.strip():  # flush trailing partial line
                if mirror_to_log:
                    log_external(buf)
                try:
                    on_line(buf)
                except Exception:
                    pass
            self._proc.wait(timeout=5)
            code = self._proc.returncode
        except Exception as exc:
            log.exception("ProcessRunner error")
            try:
                on_line(f"runner error: {exc}")
            except Exception:
                pass
        finally:
            try:
                if self._proc and self._proc.poll() is None:
                    os.killpg(os.getpgid(self._proc.pid), signal.SIGTERM)
            except Exception:
                pass
            try:
                os.close(master)
            except Exception:
                pass
            on_done(code == 0, code)

    @staticmethod
    def _readable(fd: int, timeout: float = 0.0) -> bool:
        try:
            r, _, _ = select.select([fd], [], [], timeout)
            return bool(r)
        except Exception:
            return False
