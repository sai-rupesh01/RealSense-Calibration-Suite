"""On-chip (depth) self-calibration.

Drives librealsense's built-in self-calibration via the
``auto_calibrated_device`` interface instead of clicking through
realsense-viewer. Runs in a worker thread; progress and result are reported
through callbacks so the UI stays responsive.

Pass criterion mirrors the on-chip README: |health| < ONCHIP_HEALTH_PASS.
"""
from __future__ import annotations

import threading
from typing import Callable, Optional

from app import config
from app.core.device import RS_AVAILABLE, CameraHub
from app.core.logger import get_logger

log = get_logger(__name__)

if RS_AVAILABLE:
    import pyrealsense2 as rs

# Speed presets exposed in the UI -> value passed to the SDK json config.
SPEED_PRESETS = {
    "Very fast": 0,
    "Fast": 1,
    "Medium": 2,
    "Slow (most accurate)": 3,
}


class OnChipCalibration:
    """One-shot on-chip calibration job."""

    def __init__(self, hub: CameraHub):
        self.hub = hub
        self._thread: Optional[threading.Thread] = None
        self._cancel = threading.Event()

    def run(
        self,
        speed: int = 2,
        on_progress: Callable[[float], None] = lambda p: None,
        on_done: Callable[[bool, Optional[float], str], None] = lambda ok, h, msg: None,
    ) -> None:
        """Kick off calibration on a background thread.

        ``on_done(success, health, message)`` is called exactly once.
        """
        if not RS_AVAILABLE:
            on_done(False, None, "pyrealsense2 not available in this environment.")
            return
        self._cancel.clear()
        self._thread = threading.Thread(
            target=self._worker, args=(speed, on_progress, on_done), daemon=True
        )
        self._thread.start()

    def cancel(self) -> None:
        self._cancel.set()

    # ----------------------------------------------------------------------
    def _worker(self, speed, on_progress, on_done):
        if not self.hub.pause_for("onchip"):
            on_done(False, None, "Camera is busy; could not acquire device.")
            return

        pipeline = None
        try:
            dev = self.hub.raw_device()
            if dev is None:
                on_done(False, None, "No RealSense device detected.")
                return

            try:
                cal = dev.as_auto_calibrated_device()
            except Exception as exc:
                on_done(False, None, f"Device does not support on-chip calibration: {exc}")
                return

            w, h, fps = config.ONCHIP_DEPTH
            pipeline = rs.pipeline()
            cfg = rs.config()
            cfg.enable_stream(rs.stream.depth, w, h, rs.format.z16, fps)
            log.info("Starting depth stream for on-chip calibration (%dx%d@%d).", w, h, fps)
            pipeline.start(cfg)

            # Let auto-exposure / depth settle before calibrating.
            for _ in range(30):
                pipeline.wait_for_frames(2000)

            json_cfg = '{"speed":%d, "scan parameter":0}' % int(speed)

            def _cb(progress):
                if self._cancel.is_set():
                    return
                try:
                    on_progress(float(progress))
                except Exception:
                    pass

            log.info("Running on-chip calibration (speed=%d)\u2026", speed)
            table, health_info = cal.run_on_chip_calibration(json_cfg, _cb, 30000)
            health = float(health_info[0])
            log.info("Calibration computed. Health = %.4f", health)

            if abs(health) < config.ONCHIP_HEALTH_PASS:
                cal.set_calibration_table(table)
                cal.write_calibration()
                log.info("New calibration written to device.")
                on_done(True, health,
                        f"Calibration PASSED (health {health:.3f} < "
                        f"{config.ONCHIP_HEALTH_PASS}). Written to device.")
            else:
                log.warning("Health %.3f exceeds threshold; not writing.", health)
                on_done(False, health,
                        f"Health {health:.3f} \u2265 {config.ONCHIP_HEALTH_PASS}. "
                        "Not written. Improve the scene (plain white wall, "
                        "\u22651 m, even light) and retry.")
        except Exception as exc:
            log.exception("On-chip calibration error")
            on_done(False, None, f"Calibration failed: {exc}")
        finally:
            if pipeline is not None:
                try:
                    pipeline.stop()
                except Exception:
                    pass
            self.hub.release("onchip")
