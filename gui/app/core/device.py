"""Camera hub.

Owns all interaction with ``pyrealsense2`` so the rest of the app never
imports it directly. Provides:

* device enumeration + info
* a live-preview pipeline (color stream) with a frame callback
* simple arbitration: only one consumer touches the device at a time.
  Calibrations call ``pause()`` to free the camera, then ``resume()``.

The whole module degrades gracefully if pyrealsense2 is missing, so the GUI
still launches for development on a machine without the SDK.
"""
from __future__ import annotations

import threading
import time
from typing import Callable, Optional

from app.core.logger import get_logger

log = get_logger(__name__)

try:
    import numpy as np  # noqa: F401  (used when frames are decoded)
    import pyrealsense2 as rs
    RS_AVAILABLE = True
except Exception as exc:  # pragma: no cover - depends on host
    rs = None
    np = None
    RS_AVAILABLE = False
    log.warning("pyrealsense2 not available (%s) \u2014 hardware features disabled.", exc)


class DeviceInfo:
    def __init__(self, name="", serial="", fw="", pid="", has_imu=False):
        self.name = name
        self.serial = serial
        self.fw = fw
        self.pid = pid
        self.has_imu = has_imu

    @property
    def connected(self) -> bool:
        return bool(self.serial)

    def __str__(self) -> str:
        if not self.connected:
            return "No device connected"
        imu = "IMU" if self.has_imu else "no IMU"
        return f"{self.name}  \u00b7  SN {self.serial}  \u00b7  fw {self.fw}  \u00b7  {imu}"


class CameraHub:
    """Single owner of the RealSense device for the whole application."""

    def __init__(self):
        self._ctx = rs.context() if RS_AVAILABLE else None
        self._lock = threading.Lock()
        self._owner: Optional[str] = None  # 'preview' | 'onchip' | 'imu'

        self._preview_thread: Optional[threading.Thread] = None
        self._preview_stop = threading.Event()
        self._frame_cb: Optional[Callable] = None

    # -- arbitration --------------------------------------------------------
    def acquire(self, who: str) -> bool:
        """Take exclusive use of the device. Returns False if already busy
        with a *different* owner."""
        with self._lock:
            if self._owner in (None, who):
                self._owner = who
                return True
            log.warning("Camera busy (held by %s); %s denied.", self._owner, who)
            return False

    def release(self, who: str) -> None:
        with self._lock:
            if self._owner == who:
                self._owner = None

    @property
    def owner(self) -> Optional[str]:
        return self._owner

    # -- enumeration --------------------------------------------------------
    def query(self) -> DeviceInfo:
        if not RS_AVAILABLE:
            return DeviceInfo()
        try:
            devices = self._ctx.query_devices()
            if len(devices) == 0:
                return DeviceInfo()
            dev = devices[0]

            def info(key):
                try:
                    return dev.get_info(key)
                except Exception:
                    return ""

            has_imu = False
            try:
                for s in dev.query_sensors():
                    for sp in s.get_stream_profiles():
                        st = sp.stream_type()
                        if st in (rs.stream.accel, rs.stream.gyro):
                            has_imu = True
                            break
                    if has_imu:
                        break
            except Exception:
                pass

            return DeviceInfo(
                name=info(rs.camera_info.name),
                serial=info(rs.camera_info.serial_number),
                fw=info(rs.camera_info.firmware_version),
                pid=info(rs.camera_info.product_id),
                has_imu=has_imu,
            )
        except Exception as exc:
            log.error("Device query failed: %s", exc)
            return DeviceInfo()

    def list_all(self) -> "list[DeviceInfo]":
        """Enumerate every connected RealSense device (read-only)."""
        infos: list[DeviceInfo] = []
        if not RS_AVAILABLE:
            return infos
        try:
            for dev in self._ctx.query_devices():
                def info(key, d=dev):
                    try:
                        return d.get_info(key)
                    except Exception:
                        return ""
                has_imu = False
                try:
                    for s in dev.query_sensors():
                        for sp in s.get_stream_profiles():
                            if sp.stream_type() in (rs.stream.accel, rs.stream.gyro):
                                has_imu = True
                                break
                        if has_imu:
                            break
                except Exception:
                    pass
                infos.append(DeviceInfo(
                    name=info(rs.camera_info.name),
                    serial=info(rs.camera_info.serial_number),
                    fw=info(rs.camera_info.firmware_version),
                    pid=info(rs.camera_info.product_id),
                    has_imu=has_imu,
                ))
        except Exception as exc:
            log.error("list_all failed: %s", exc)
        return infos

    def raw_device(self):
        """Return the underlying rs.device or None (used by calibrations)."""
        if not RS_AVAILABLE:
            return None
        devices = self._ctx.query_devices()
        return devices[0] if len(devices) else None

    # -- live preview -------------------------------------------------------
    def start_preview(self, frame_cb: Callable, width: int, height: int, fps: int) -> bool:
        """Begin streaming color frames; ``frame_cb`` receives a numpy RGB
        array on a background thread."""
        if not RS_AVAILABLE:
            log.error("Cannot preview: pyrealsense2 unavailable.")
            return False
        if not self.acquire("preview"):
            return False
        self._frame_cb = frame_cb
        self._preview_stop.clear()
        self._preview_thread = threading.Thread(
            target=self._preview_loop, args=(width, height, fps), daemon=True
        )
        self._preview_thread.start()
        return True

    def stop_preview(self) -> None:
        self._preview_stop.set()
        t = self._preview_thread
        if t and t.is_alive():
            t.join(timeout=2.0)
        self._preview_thread = None
        self.release("preview")

    def is_previewing(self) -> bool:
        return self._preview_thread is not None and self._preview_thread.is_alive()

    def _preview_loop(self, width, height, fps):
        pipeline = rs.pipeline(self._ctx)
        cfg = rs.config()
        cfg.enable_stream(rs.stream.color, width, height, rs.format.rgb8, fps)
        try:
            pipeline.start(cfg)
            log.info("Preview started (%dx%d @ %dfps).", width, height, fps)
        except Exception as exc:
            log.error("Preview failed to start: %s", exc)
            self.release("preview")
            return
        try:
            while not self._preview_stop.is_set():
                try:
                    frames = pipeline.wait_for_frames(1000)
                except Exception:
                    continue
                color = frames.get_color_frame()
                if not color:
                    continue
                img = np.asanyarray(color.get_data())  # HxWx3 RGB
                if self._frame_cb:
                    try:
                        self._frame_cb(img)
                    except Exception as exc:
                        log.debug("frame_cb error: %s", exc)
        finally:
            try:
                pipeline.stop()
            except Exception:
                pass
            log.info("Preview stopped.")

    # -- pause/resume for calibrations -------------------------------------
    def pause_for(self, who: str) -> bool:
        """Free the device so ``who`` (a calibration) can use it. Returns
        whether the device is now available to that owner."""
        was_previewing = self.is_previewing()
        if was_previewing:
            self.stop_preview()
            time.sleep(0.3)  # let the SDK fully release the USB endpoints
        return self.acquire(who)
