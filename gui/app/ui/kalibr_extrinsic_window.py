"""Kalibr camera-IMU extrinsic calibration window (ROS1 Noetic)."""
import tkinter as tk
from tkinter import ttk

from app import guides

from app.core import rosenv
from app.core.kalibr import Kalibr
from app.ui.data_picker import DataPicker
from app.ui.theme import PALETTE
from app.ui.widgets import Card, Collapsible, LogView, StatusDot, fill_guide


class KalibrExtrinsicWindow(tk.Toplevel):
    def __init__(self, app):
        super().__init__(app)
        self.app = app
        self.cal = Kalibr()

        self.title("Kalibr \u00b7 Camera\u2013IMU Extrinsics (ROS1)")
        self.configure(bg=PALETTE["bg"])
        self.geometry("710x760")
        self.minsize(660, 660)
        self.protocol("WM_DELETE_WINDOW", self._close)

        root = ttk.Frame(self, style="TFrame")
        root.pack(fill="both", expand=True, padx=16, pady=16)

        ttk.Label(root, text="Kalibr \u2014 Camera\u2013IMU Extrinsics",
                  style="Title.TLabel").pack(anchor="w")
        ttk.Label(root, style="Muted.TLabel", background=PALETTE["bg"], wraplength=620,
                  justify="left",
                  text="Finds the transform between camera and IMU frames from a "
                       "rosbag of the rig moving in front of the AprilGrid. Needs "
                       "camchain.yaml (from intrinsics) and imu.yaml (from Allan "
                       "Variance). Runs kalibr_calibrate_imu_camera.").pack(
            anchor="w", pady=(2, 14))
        # Collapsed by default: guidance stays one click away without
        # competing with the log panel for vertical space.
        _g = guides.STEPS["kalibr_extrinsic"]
        _how = Collapsible(root, title="How this works")
        _how.pack(fill="x", pady=(0, 12))
        fill_guide(_how.body, what=_g["what"], needs=_g["needs"],
                   produces=_g["produces"], tips=_g["tips"], wrap=600)


        inp = Card(root, title="Inputs")
        inp.pack(fill="x")
        self.bag = DataPicker(inp.body, "Motion bag", patterns=(".bag",))
        self.bag.pack(fill="x", pady=4)
        self.cam = DataPicker(inp.body, "camchain", patterns=(".yaml", ".yml"),
                              prefer=("camchain",))
        self.cam.pack(fill="x", pady=4)
        self.imu = DataPicker(inp.body, "imu yaml", patterns=(".yaml", ".yml"),
                              prefer=("imu.yaml",))
        self.imu.pack(fill="x", pady=4)
        self.target = DataPicker(inp.body, "target yaml", patterns=(".yaml", ".yml"),
                                 prefer=("target.yaml", "target"))
        self.target.pack(fill="x", pady=4)

        ctl = Card(root, title="Run")
        ctl.pack(fill="x", pady=(14, 0))
        row = ttk.Frame(ctl.body, style="Surface.TFrame")
        row.pack(fill="x")
        self.run_btn = ttk.Button(row, text="Run Extrinsic Calibration",
                                  style="Accent.TButton", command=self._run)
        self.run_btn.pack(side="left")
        self.stop_btn = ttk.Button(row, text="Stop", style="Danger.TButton",
                                   command=self._stop, state="disabled")
        self.stop_btn.pack(side="left", padx=8)
        self.dot = StatusDot(row, text="idle", state="idle")
        self.dot.pack(side="right")

        logcard = Card(root, title="Output")
        logcard.pack(fill="both", expand=True, pady=(14, 0))
        self.log = LogView(logcard.body, height=10)
        self.log.pack(fill="both", expand=True)

    # ----------------------------------------------------------------------
    def _busy(self, busy):
        self.run_btn.configure(state="disabled" if busy else "normal")
        self.stop_btn.configure(state="normal" if busy else "disabled")

    def _run(self):
        for name, picker in [("motion bag", self.bag), ("camchain", self.cam),
                             ("imu yaml", self.imu), ("target", self.target)]:
            if not picker.value:
                self.log.append(f"ERROR: select a {name} file.")
                return
        # This window takes three different yamls, so a mix-up is easy and
        # Kalibr's own error for it is deep and unhelpful. Check each file
        # declares the key that identifies its kind before spending a run.
        for picker, key, kind in [
            (self.cam, "cam0", "a camchain (from Kalibr Camera Intrinsics)"),
            (self.imu, "accelerometer_noise_density", "an imu.yaml (from Allan Variance)"),
            (self.target, "target_type", "an AprilGrid target yaml"),
        ]:
            if key not in rosenv.yaml_top_keys(picker.value):
                self.log.append(
                    f"ERROR: '{picker.value}' has no '{key}' key, so it is not "
                    f"{kind}. Check the inputs above.")
                return
        self._busy(True)
        self.dot.set("warn", "running\u2026")
        self.log.append(f"kalibr_calibrate_imu_camera on '{self.bag.value}'\u2026")
        self.cal.run_extrinsic(
            self.bag.value, self.cam.value, self.imu.value, self.target.value,
            on_line=lambda s: self.app.dispatch(lambda: self.log.append(s)),
            on_done=self._done)

    def _done(self, ok, code):
        def update():
            self._busy(False)
            self.dot.set("ok" if ok else "err", "done" if ok else "failed")
            self.log.append("camchain-imucam + report written to /data." if ok
                            else f"Exited with code {code}.")
        self.app.dispatch(update)

    def _stop(self):
        self.cal.stop()
        self.log.append("Stop requested\u2026")

    def _close(self):
        try:
            self.cal.stop()
        finally:
            self.app.child_closed("kalibr_extrinsic")
            self.destroy()
