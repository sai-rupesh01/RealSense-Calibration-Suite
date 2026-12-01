"""Kalibr camera intrinsic calibration window (ROS1 Noetic)."""
import tkinter as tk
from tkinter import ttk

from app import config, guides
from app.core import rosenv
from app.core.kalibr import Kalibr, write_aprilgrid
from app.ui.data_picker import DataPicker
from app.ui.theme import FONTS, PALETTE
from app.ui.widgets import Card, Collapsible, LogView, StatusDot, fill_guide


class KalibrIntrinsicWindow(tk.Toplevel):
    def __init__(self, app):
        super().__init__(app)
        self.app = app
        self.cal = Kalibr()

        self.title("Kalibr \u00b7 Camera Intrinsics (ROS1)")
        self.configure(bg=PALETTE["bg"])
        # Tallest window in the app: two pickers, three parameter fields, the
        # AprilGrid generator and a log panel all stack vertically.
        self.geometry("730x940")
        self.minsize(690, 700)
        self.protocol("WM_DELETE_WINDOW", self._close)

        root = ttk.Frame(self, style="TFrame")
        root.pack(fill="both", expand=True, padx=16, pady=16)

        ttk.Label(root, text="Kalibr \u2014 Camera Intrinsics",
                  style="Title.TLabel").pack(anchor="w")
        ttk.Label(root, style="Muted.TLabel", background=PALETTE["bg"], wraplength=640,
                  justify="left",
                  text="Calibrates camera intrinsics from a rosbag of the camera "
                       "viewing an AprilGrid. Produces camchain.yaml. Runs "
                       "kalibr_calibrate_cameras in the ROS1 container.").pack(
            anchor="w", pady=(2, 14))
        # Collapsed by default: guidance stays one click away without
        # competing with the log panel for vertical space.
        _g = guides.STEPS["kalibr_intrinsic"]
        _how = Collapsible(root, title="How this works")
        _how.pack(fill="x", pady=(0, 12))
        fill_guide(_how.body, what=_g["what"], needs=_g["needs"],
                   produces=_g["produces"], tips=_g["tips"], wrap=620)


        # Inputs ------------------------------------------------------------
        inp = Card(root, title="Inputs")
        inp.pack(fill="x")
        self.bag = DataPicker(inp.body, "Camera bag", patterns=(".bag",))
        self.bag.pack(fill="x", pady=4)
        self.target = DataPicker(inp.body, "Target yaml", patterns=(".yaml", ".yml"),
                                 prefer=("target.yaml", "target"))
        self.target.pack(fill="x", pady=4)

        # Parameters --------------------------------------------------------
        par = Card(root, title="Parameters")
        par.pack(fill="x", pady=(14, 0))
        self.models = self._field(par.body, "models", config.KALIBR_DEFAULTS["models"], 40)
        self.topics = self._field(par.body, "topics", config.KALIBR_DEFAULTS["topics"], 40)
        self.bag_freq = self._field(par.body, "bag-freq", config.KALIBR_DEFAULTS["bag_freq"], 10)

        # AprilGrid generator ----------------------------------------------
        ag = Card(root, title="Generate target.yaml (optional)")
        ag.pack(fill="x", pady=(14, 0))
        grid = ttk.Frame(ag.body, style="Surface.TFrame")
        grid.pack(fill="x")
        self.ag = {}
        d = config.APRILGRID_DEFAULTS
        for i, (k, val) in enumerate([("tagRows", d["tagRows"]), ("tagCols", d["tagCols"]),
                                      ("tagSize", d["tagSize"]), ("tagSpacing", d["tagSpacing"])]):
            ttk.Label(grid, text=k, style="Surface.TLabel").grid(row=0, column=i * 2,
                                                                 padx=(0 if i == 0 else 10, 4))
            var = tk.StringVar(value=str(val))
            ttk.Entry(grid, textvariable=var, width=7).grid(row=0, column=i * 2 + 1)
            self.ag[k] = var
        ttk.Button(ag.body, text="Write target.yaml to /data",
                   command=self._gen_target).pack(anchor="w", pady=(10, 0))

        # Controls ----------------------------------------------------------
        ctl = Card(root, title="Run")
        ctl.pack(fill="x", pady=(14, 0))
        row = ttk.Frame(ctl.body, style="Surface.TFrame")
        row.pack(fill="x")
        self.run_btn = ttk.Button(row, text="Run Intrinsic Calibration",
                                  style="Accent.TButton", command=self._run)
        self.run_btn.pack(side="left")
        self.stop_btn = ttk.Button(row, text="Stop", style="Danger.TButton",
                                   command=self._stop, state="disabled")
        self.stop_btn.pack(side="left", padx=8)
        self.dot = StatusDot(row, text="idle", state="idle")
        self.dot.pack(side="right")

        logcard = Card(root, title="Output")
        logcard.pack(fill="both", expand=True, pady=(14, 0))
        self.log = LogView(logcard.body, height=9)
        self.log.pack(fill="both", expand=True)

    def _field(self, parent, label, default, width):
        row = ttk.Frame(parent, style="Surface.TFrame")
        row.pack(fill="x", pady=3)
        ttk.Label(row, text=label, style="Surface.TLabel", width=10).pack(side="left")
        var = tk.StringVar(value=str(default))
        ttk.Entry(row, textvariable=var, width=width).pack(side="left", fill="x", expand=True)
        return var

    # ----------------------------------------------------------------------
    def _gen_target(self):
        try:
            vals = {k: v.get() for k, v in self.ag.items()}
            path = write_aprilgrid(vals)
            self.log.append(f"Wrote {path}")
            self.target.refresh()
        except Exception as exc:
            self.log.append(f"ERROR: {exc}")

    def _busy(self, busy):
        self.run_btn.configure(state="disabled" if busy else "normal")
        self.stop_btn.configure(state="normal" if busy else "disabled")

    def _run(self):
        if not self.bag.value or not self.target.value:
            self.log.append("ERROR: select both a camera bag and a target yaml.")
            return
        # Catch the wrong-yaml case here: Kalibr's own failure for this is deep
        # and unhelpful, and several unrelated yamls live in /data.
        if "target_type" not in rosenv.yaml_top_keys(self.target.value):
            self.log.append(
                f"ERROR: '{self.target.value}' has no 'target_type' key, so it "
                "is not an AprilGrid target. Pick the target yaml, or generate "
                "one with 'Write target.yaml to /data' below.")
            return
        self._busy(True)
        self.dot.set("warn", "running\u2026")
        self.log.append(f"kalibr_calibrate_cameras on '{self.bag.value}'\u2026")
        self.cal.run_intrinsic(
            self.bag.value, self.target.value,
            self.models.get(), self.topics.get(), self.bag_freq.get(),
            on_line=lambda s: self.app.dispatch(lambda: self.log.append(s)),
            on_done=self._done)

    def _done(self, ok, code):
        def update():
            self._busy(False)
            self.dot.set("ok" if ok else "err", "done" if ok else "failed")
            self.log.append("camchain + report written to /data." if ok
                            else f"Exited with code {code}.")
        self.app.dispatch(update)

    def _stop(self):
        self.cal.stop()
        self.log.append("Stop requested\u2026")

    def _close(self):
        try:
            self.cal.stop()
        finally:
            self.app.child_closed("kalibr_intrinsic")
            self.destroy()
