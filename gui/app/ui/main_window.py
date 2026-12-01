"""Main application window (the dashboard / launcher).

Owns the shared CameraHub, the cross-thread dispatcher, and the singleton
child windows. Adding a new calibration is a three-step change:
  1. write a core module under app/core/
  2. write a Toplevel under app/ui/
  3. register a launch button + open_* method here.
"""
import queue
import threading

import tkinter as tk
from tkinter import ttk

from app import config
from app.core.device import RS_AVAILABLE, CameraHub
from app.core.logger import get_logger
from app.core import rosenv
from app.ui import theme
from app.ui.allan_window import AllanWindow
from app.ui.bagconvert_window import BagConvertWindow
from app.ui.debug_window import DebugWindow
from app.ui.guide_window import GuideWindow
from app.ui.imu_window import ImuWindow
from app.ui.kalibr_extrinsic_window import KalibrExtrinsicWindow
from app.ui.kalibr_intrinsic_window import KalibrIntrinsicWindow
from app.ui.onchip_window import OnChipWindow
from app.ui.preview import PreviewPanel
from app.ui.theme import FONTS, PALETTE
from app.ui.widgets import Card, StatusDot

log = get_logger(__name__)


class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title(config.APP_NAME)
        # Tall enough for the whole left column: Device, On-Device, the four
        # VIO rows and Tools. At 780 the Tools card fell off the bottom edge.
        self.geometry("1120x920")
        self.minsize(960, 640)

        theme.apply_theme(self)
        self.hub = CameraHub()

        self._queue: "queue.Queue" = queue.Queue()
        self._children = {}  # name -> Toplevel

        self._build()
        self._drain()
        self._refresh_device()
        self._refresh_ros()
        self.protocol("WM_DELETE_WINDOW", self._quit)

    # -- cross-thread dispatch ---------------------------------------------
    def dispatch(self, fn):
        """Schedule ``fn`` to run on the Tk main thread."""
        self._queue.put(fn)

    def _drain(self):
        try:
            while True:
                fn = self._queue.get_nowait()
                try:
                    fn()
                except Exception as exc:
                    log.debug("dispatched fn error: %s", exc)
        except queue.Empty:
            pass
        self.after(40, self._drain)

    # -- layout ------------------------------------------------------------
    def _build(self):
        outer = ttk.Frame(self, style="TFrame")
        outer.pack(fill="both", expand=True, padx=18, pady=18)

        # Header
        header = ttk.Frame(outer, style="TFrame")
        header.pack(fill="x")
        ttk.Label(header, text=config.APP_NAME, style="Title.TLabel").pack(side="left")
        ttk.Label(header, text=f"v{config.VERSION}", style="TLabel",
                  foreground=PALETTE["muted"]).pack(side="left", padx=8, pady=(6, 0))

        # Two columns
        body = ttk.Frame(outer, style="TFrame")
        body.pack(fill="both", expand=True, pady=(16, 0))
        body.columnconfigure(0, weight=1, uniform="col")
        body.columnconfigure(1, weight=1, uniform="col")
        body.rowconfigure(0, weight=1)

        left = ttk.Frame(body, style="TFrame")
        left.grid(row=0, column=0, sticky="nsew", padx=(0, 9))
        right = ttk.Frame(body, style="TFrame")
        right.grid(row=0, column=1, sticky="nsew", padx=(9, 0))

        # Device card
        devcard = Card(left, title="Device")
        devcard.pack(fill="x")
        self.dev_dot = StatusDot(devcard.body, text="checking\u2026", state="idle")
        self.dev_dot.pack(anchor="w")
        self.dev_info = ttk.Label(devcard.body, text="", style="Muted.TLabel",
                                  wraplength=420, justify="left")
        self.dev_info.pack(anchor="w", pady=(8, 0))
        ttk.Button(devcard.body, text="Refresh", command=self._refresh_device
                   ).pack(anchor="w", pady=(12, 0))

        # On-device calibrations
        calcard = Card(left, title="On-Device (RealSense)")
        calcard.pack(fill="x", pady=(14, 0))
        self._action(calcard.body, "On-Chip Depth Calibration",
                     "Improve depth accuracy against a white wall.",
                     self.open_onchip)
        self._action(calcard.body, "IMU Intrinsic Calibration",
                     "6-position accel/gyro calibration (D435i, D455, T265).",
                     self.open_imu)

        # ROS VIO pipeline
        roscard = Card(left, title="VIO Pipeline (ROS)")
        roscard.pack(fill="x", pady=(14, 0))
        statrow = ttk.Frame(roscard.body, style="Surface.TFrame")
        statrow.pack(fill="x", pady=(0, 8))
        self.allan_dot = StatusDot(statrow, text="allan: ?", state="idle")
        self.allan_dot.pack(side="left")
        self.kalibr_dot = StatusDot(statrow, text="kalibr: ?", state="idle")
        self.kalibr_dot.pack(side="left", padx=(12, 0))
        ttk.Button(statrow, text="Refresh", command=self._refresh_ros).pack(side="right")

        self._action(roscard.body, "1 \u00b7 Allan Variance \u2192 imu.yaml",
                     "IMU noise model from a long stationary bag (ROS2).",
                     self.open_allan)
        self._action(roscard.body, "\u2022 ROS2 \u2192 ROS1 Bag Converter",
                     "Kalibr needs a ROS1 .bag; RealSense records ROS2.",
                     self.open_bagconvert, accent=False)
        self._action(roscard.body, "2 \u00b7 Kalibr Camera Intrinsics",
                     "camchain.yaml from an AprilGrid bag (ROS1).",
                     self.open_kalibr_intrinsic)
        self._action(roscard.body, "3 \u00b7 Kalibr Camera\u2013IMU Extrinsics",
                     "Camera\u2194IMU transform using both yamls (ROS1).",
                     self.open_kalibr_extrinsic)

        # Diagnostics
        diagcard = Card(left, title="Tools")
        diagcard.pack(fill="x", pady=(14, 0))
        # Side-by-side rather than two _action rows: the left column is
        # already full, and these two need no per-item description.
        toolrow = ttk.Frame(diagcard.body, style="Surface.TFrame")
        toolrow.pack(fill="x")
        ttk.Button(toolrow, text="Calibration Guide", style="Accent.TButton",
                   command=self.open_guide).pack(side="left")
        ttk.Button(toolrow, text="Diagnostics & Terminal",
                   command=self.open_debug).pack(side="left", padx=8)
        ttk.Label(diagcard.body, style="Muted.TLabel", wraplength=460,
                  justify="left",
                  text="New here? Open the guide — it explains what every step "
                       "does and shows which inputs are already in data/.").pack(
            anchor="w", pady=(10, 0))

        # Preview (right column)
        self.preview = PreviewPanel(right, self)
        self.preview.pack(fill="both", expand=True)

        if not RS_AVAILABLE:
            log.warning("Running without pyrealsense2 \u2014 GUI is in preview-only "
                        "mode; calibration actions will report unavailability.")

    def _action(self, parent, title, subtitle, command, accent=True):
        row = ttk.Frame(parent, style="Surface.TFrame")
        row.pack(fill="x", pady=6)
        txt = ttk.Frame(row, style="Surface.TFrame")
        txt.pack(side="left", fill="x", expand=True)
        ttk.Label(txt, text=title, style="Surface.TLabel",
                  font=FONTS["body_b"]).pack(anchor="w")
        ttk.Label(txt, text=subtitle, style="Muted.TLabel").pack(anchor="w")
        ttk.Button(row, text="Open",
                   style="Accent.TButton" if accent else "TButton",
                   command=command).pack(side="right")

    # -- device ------------------------------------------------------------
    def _refresh_device(self):
        info = self.hub.query()
        if info.connected:
            self.dev_dot.set("ok", info.name)
            self.dev_info.configure(text=str(info))
        elif not RS_AVAILABLE:
            self.dev_dot.set("err", "SDK unavailable")
            self.dev_info.configure(
                text="pyrealsense2 is not installed in this environment.")
        else:
            self.dev_dot.set("warn", "no device")
            self.dev_info.configure(
                text="No RealSense device detected. Check USB 3.0 connection.")

    def _refresh_ros(self):
        """Check the ROS sibling containers in the background."""
        def work():
            allan = rosenv.container_up(config.ALLAN_CONTAINER)
            kalibr = rosenv.container_up(config.KALIBR_CONTAINER)

            def update():
                self.allan_dot.set("ok" if allan else "err",
                                   "allan: up" if allan else "allan: down")
                self.kalibr_dot.set("ok" if kalibr else "err",
                                    "kalibr: up" if kalibr else "kalibr: down")
            self.dispatch(update)

        threading.Thread(target=work, daemon=True).start()

    # -- child windows (singletons) ----------------------------------------
    def _open_singleton(self, name, factory):
        win = self._children.get(name)
        if win is not None and win.winfo_exists():
            win.lift()
            win.focus_force()
            return
        self._children[name] = factory(self)

    def open_onchip(self):
        self._open_singleton("onchip", OnChipWindow)

    def open_imu(self):
        self._open_singleton("imu", ImuWindow)

    def open_allan(self):
        self._open_singleton("allan", AllanWindow)

    def open_bagconvert(self):
        self._open_singleton("bagconvert", BagConvertWindow)

    def open_kalibr_intrinsic(self):
        self._open_singleton("kalibr_intrinsic", KalibrIntrinsicWindow)

    def open_kalibr_extrinsic(self):
        self._open_singleton("kalibr_extrinsic", KalibrExtrinsicWindow)

    def open_guide(self):
        self._open_singleton("guide", GuideWindow)

    def open_debug(self):
        self._open_singleton("debug", DebugWindow)

    def child_closed(self, name):
        self._children.pop(name, None)

    # -- shutdown ----------------------------------------------------------
    def _quit(self):
        try:
            self.hub.stop_preview()
        except Exception:
            pass
        for win in list(self._children.values()):
            try:
                win.destroy()
            except Exception:
                pass
        self.destroy()
