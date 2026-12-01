"""IMU intrinsic calibration.

Rather than re-deriving Intel's least-squares fit, we run their official
``rs-imu-calibration.py`` inside a pseudo-terminal and wrap a nice GUI around
it. The PTY gives the child a real terminal so its interactive prompts flush
correctly. We:

* stream every line out to the log / console callback
* detect the "Align to direction: [...] <label>" prompts and report the
  current target orientation to the UI
* auto-answer the "save raw data" prompt
* answer the "write to eeprom" prompt according to the user's choice
* detect completion / success

This keeps Intel's tested algorithm authoritative while letting us present
orientation guidance, progress, and styling.
"""
from __future__ import annotations

import os
import pty
import re
import select
import signal
import subprocess
import threading
from typing import Callable, Optional

from app import config
from app.core.device import CameraHub
from app.core.logger import get_logger, log_external

log = get_logger(__name__)

# The trailing [\r\n] is load-bearing: the script print()s this line, so it is
# always newline-terminated, and requiring the terminator stops us matching a
# half-arrived line when a read lands mid-label. Without it a split chunk
# yields a truncated label ("...device facing"), which no IMU_POSITIONS entry
# matches, so the badge falls back to "?" and the position dots stall.
_ALIGN_RE = re.compile(r"Align to direction:\s*\[([^\]]*)\]\s*([^\r\n]*)[\r\n]")
_SAVE_RE = re.compile(r"save the raw data", re.IGNORECASE)
# The script's actual prompt is "Would you like to write the results to the
# camera? (Y/N)" \u2014 no the word "eeprom".
_EEPROM_RE = re.compile(r"write the results to the camera", re.IGNORECASE)
_SUCCESS_RE = re.compile(r"SUCCESS.*saved calibration|^Done\.?$", re.IGNORECASE | re.MULTILINE)


class ImuCalibration:
    """Runs one IMU calibration session as a subprocess."""

    def __init__(self, hub: CameraHub):
        self.hub = hub
        self._proc: Optional[subprocess.Popen] = None
        self._master_fd: Optional[int] = None
        self._reader: Optional[threading.Thread] = None
        self._stop = threading.Event()

    # ----------------------------------------------------------------------
    def run(
        self,
        write_to_device: bool,
        save_footer: str = "",
        on_line: Callable[[str], None] = lambda s: None,
        on_orientation: Callable[[int, str], None] = lambda idx, label: None,
        on_done: Callable[[bool, str], None] = lambda ok, msg: None,
    ) -> None:
        """Start the calibration session on a background thread.

        ``on_orientation(index, label)`` fires when a new position is
        requested (index is 0-based, -1 if unmatched). ``on_done`` fires once.
        """
        if not os.path.exists(config.IMU_SCRIPT):
            on_done(False, f"IMU script not found at {config.IMU_SCRIPT}.")
            return
        if not self.hub.pause_for("imu"):
            on_done(False, "Camera is busy; could not acquire device.")
            return

        self._stop.clear()
        self._reader = threading.Thread(
            target=self._worker,
            args=(write_to_device, save_footer, on_line, on_orientation, on_done),
            daemon=True,
        )
        self._reader.start()

    def stop(self) -> None:
        self._stop.set()
        if self._proc and self._proc.poll() is None:
            try:
                self._proc.send_signal(signal.SIGINT)
            except Exception:
                pass

    def is_running(self) -> bool:
        return self._proc is not None and self._proc.poll() is None

    # ----------------------------------------------------------------------
    def _label_index(self, label: str) -> int:
        label = label.strip().lower()
        for i, (name, _hint) in enumerate(config.IMU_POSITIONS):
            if name.lower() in label or label in name.lower():
                return i
        return -1

    def _worker(self, write_to_device, save_footer, on_line, on_orientation, on_done):
        master, slave = pty.openpty()
        self._master_fd = master
        success = False
        message = "Calibration ended."
        try:
            self._proc = subprocess.Popen(
                ["python3", "-u", config.IMU_SCRIPT],
                stdin=slave, stdout=slave, stderr=slave,
                close_fds=True,
                preexec_fn=os.setsid,
                cwd=config.OUTPUT_DIR if os.path.isdir(config.OUTPUT_DIR) else None,
            )
            os.close(slave)  # parent keeps only the master end

            buf = ""
            raw_tail = ""  # rolling window of raw output, for prompt matching
            last_align_label = None
            answered_save = False
            answered_eeprom = False

            while not self._stop.is_set():
                if self._proc.poll() is not None and not self._readable(master):
                    break
                if not self._readable(master, timeout=0.2):
                    continue
                try:
                    chunk = os.read(master, 4096)
                except OSError:
                    break
                if not chunk:
                    break
                text = chunk.decode("utf-8", errors="replace")
                buf += text

                # Surface output line-by-line (also handle \r progress bars).
                while True:
                    nl = min(
                        [p for p in (buf.find("\n"), buf.find("\r")) if p != -1],
                        default=-1,
                    )
                    if nl == -1:
                        break
                    line, buf = buf[:nl], buf[nl + 1:]
                    if line:
                        log_external(line)
                        try:
                            on_line(line)
                        except Exception:
                            pass

                # Prompt matching runs against a rolling window of RAW output,
                # never against `buf`: the drain loop above strips everything
                # up to the last newline, and the align and save prompts both
                # carry embedded newlines, so by the time we inspect `buf` the
                # text we need to match has already been consumed. The window
                # also spans chunk boundaries, so a prompt split across two
                # reads still matches, and we act on the LAST align seen in it
                # rather than the first, so a burst that announces the next
                # position doesn't get skipped.
                raw_tail = (raw_tail + text)[-4096:]
                matches = list(_ALIGN_RE.finditer(raw_tail))
                if matches:
                    m = matches[-1]
                    label = m.group(2).strip()
                    if label != last_align_label:
                        last_align_label = label
                        idx = self._label_index(label)
                        try:
                            on_orientation(idx, label or f"Position {idx + 1}")
                        except Exception:
                            pass

                if not answered_save and _SAVE_RE.search(raw_tail):
                    answered_save = True
                    os.write(master, (save_footer + "\n").encode())
                    log.info("Answered save-raw-data prompt (footer=%r).", save_footer)

                if not answered_eeprom and _EEPROM_RE.search(raw_tail):
                    answered_eeprom = True
                    reply = "Y\n" if write_to_device else "N\n"
                    os.write(master, reply.encode())
                    log.info("Answered eeprom-write prompt with %s.", reply.strip())

                if _SUCCESS_RE.search(raw_tail):
                    success = True

            self._proc.wait(timeout=5)
            if success or self._proc.returncode == 0:
                success = True
                message = ("Calibration written to device."
                           if write_to_device else
                           "Calibration computed (not written to device).")
            else:
                message = f"Script exited with code {self._proc.returncode}."
        except Exception as exc:
            log.exception("IMU calibration error")
            message = f"IMU calibration failed: {exc}"
            success = False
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
            self._master_fd = None
            self.hub.release("imu")
            on_done(success, message)

    @staticmethod
    def _readable(fd: int, timeout: float = 0.0) -> bool:
        try:
            r, _, _ = select.select([fd], [], [], timeout)
            return bool(r)
        except Exception:
            return False
