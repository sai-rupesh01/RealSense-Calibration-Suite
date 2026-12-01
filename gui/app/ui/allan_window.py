"""Allan Variance window (ROS2)."""
import tkinter as tk
from tkinter import ttk

from app import config, guides
from app.core.allan import AllanVariance
from app.ui.data_picker import DataPicker
from app.ui.theme import FONTS, PALETTE
from app.ui.widgets import Card, Collapsible, LogView, StatusDot, fill_guide


class AllanWindow(tk.Toplevel):
    def __init__(self, app):
        super().__init__(app)
        self.app = app
        self.cal = AllanVariance()

        self.title("Allan Variance \u00b7 IMU Noise (ROS2)")
        self.configure(bg=PALETTE["bg"])
        self.geometry("710x870")
        self.minsize(660, 740)
        self.protocol("WM_DELETE_WINDOW", self._close)

        root = ttk.Frame(self, style="TFrame")
        root.pack(fill="both", expand=True, padx=16, pady=16)

        ttk.Label(root, text="Allan Variance \u2014 IMU Noise Model",
                  style="Title.TLabel").pack(anchor="w")
        ttk.Label(root, style="Muted.TLabel", background=PALETTE["bg"], wraplength=620,
                  justify="left",
                  text="Computes IMU noise parameters from a long stationary "
                       "recording (\u22653 h) and produces imu.yaml for Kalibr. "
                       "Runs allan_variance_ros2 in the ROS2 container.").pack(
            anchor="w", pady=(2, 14))
        # Collapsed by default: guidance stays one click away without
        # competing with the log panel for vertical space.
        _g = guides.STEPS["allan"]
        _how = Collapsible(root, title="How this works")
        _how.pack(fill="x", pady=(0, 12))
        fill_guide(_how.body, what=_g["what"], needs=_g["needs"],
                   produces=_g["produces"], tips=_g["tips"], wrap=600)


        # Inputs ------------------------------------------------------------
        inp = Card(root, title="Inputs")
        inp.pack(fill="x")
        self.bag = DataPicker(inp.body, "ROS2 bag", dirs_only=True)
        self.bag.pack(fill="x", pady=4)
        ttk.Label(inp.body, style="Muted.TLabel",
                  text="Pick the folder containing the stationary-IMU rosbag.").pack(
            anchor="w", pady=(0, 6))

        # Config fields -----------------------------------------------------
        cfgcard = Card(root, title="d455_imu_config.yaml")
        cfgcard.pack(fill="x", pady=(14, 0))
        self.fields = {}
        d = config.ALLAN_DEFAULTS
        self._field(cfgcard.body, "imu_topic", d["imu_topic"], width=30)
        self._field(cfgcard.body, "imu_rate", d["imu_rate"])
        self._field(cfgcard.body, "measure_rate", d["measure_rate"])
        self._field(cfgcard.body, "sequence_duration", d["sequence_duration"])
        self._field(cfgcard.body, "sequence_offset", d["sequence_offset"])
        ttk.Label(cfgcard.body, style="Muted.TLabel",
                  text="Written to /data/d455_imu_config.yaml when you run.").pack(
            anchor="w", pady=(6, 0))

        # Controls ----------------------------------------------------------
        ctl = Card(root, title="Run")
        ctl.pack(fill="x", pady=(14, 0))
        row = ttk.Frame(ctl.body, style="Surface.TFrame")
        row.pack(fill="x")
        self.run_btn = ttk.Button(row, text="1 \u00b7 Compute CSV",
                                  style="Accent.TButton", command=self._run_allan)
        self.run_btn.pack(side="left")
        self.analyze_btn = ttk.Button(row, text="2 \u00b7 Analyze \u2192 imu.yaml",
                                      command=self._run_analysis)
        self.analyze_btn.pack(side="left", padx=8)
        self.stop_btn = ttk.Button(row, text="Stop", style="Danger.TButton",
                                   command=self._stop, state="disabled")
        self.stop_btn.pack(side="left")
        self.dot = StatusDot(row, text="idle", state="idle")
        self.dot.pack(side="right")
        ttk.Label(ctl.body, style="Muted.TLabel",
                  text="Stage 1 reads the whole bag and can take many minutes. "
                       "Stage 2 writes imu.yaml to /data.").pack(anchor="w", pady=(8, 0))

        # Output ------------------------------------------------------------
        logcard = Card(root, title="Output")
        logcard.pack(fill="both", expand=True, pady=(14, 0))
        self.log = LogView(logcard.body, height=10)
        self.log.pack(fill="both", expand=True)

    def _field(self, parent, key, default, width=14):
        row = ttk.Frame(parent, style="Surface.TFrame")
        row.pack(fill="x", pady=3)
        ttk.Label(row, text=key, style="Surface.TLabel", width=18).pack(side="left")
        var = tk.StringVar(value=str(default))
        ttk.Entry(row, textvariable=var, width=width).pack(side="left")
        self.fields[key] = var

    # ----------------------------------------------------------------------
    def _values(self):
        return {k: v.get() for k, v in self.fields.items()}

    def _busy(self, busy):
        state = "disabled" if busy else "normal"
        self.run_btn.configure(state=state)
        self.analyze_btn.configure(state=state)
        self.stop_btn.configure(state="normal" if busy else "disabled")

    def _run_allan(self):
        if not self.bag.value:
            self.log.append("ERROR: no ROS2 bag selected. Drop one in data/ and refresh.")
            return
        try:
            cfg_path = self.cal.write_config(self._values())
        except Exception as exc:
            self.log.append(f"ERROR writing config: {exc}")
            return
        self._busy(True)
        self.dot.set("warn", "computing\u2026")
        self.log.append(f"Stage 1: allan_variance on '{self.bag.value}'\u2026")
        self.cal.run_allan(
            self.bag.value, cfg_path.rsplit("/", 1)[-1],
            on_line=lambda s: self.app.dispatch(lambda: self.log.append(s)),
            on_done=self._done_factory("CSV computed (allan_variance.csv in /data)."))

    def _run_analysis(self):
        self._busy(True)
        self.dot.set("warn", "analyzing\u2026")
        self.log.append("Stage 2: analysis \u2192 imu.yaml\u2026")
        self.cal.run_analysis(
            on_line=lambda s: self.app.dispatch(lambda: self.log.append(s)),
            on_done=self._done_factory("imu.yaml written to /data."))

    def _done_factory(self, ok_msg):
        def on_done(ok, code):
            def update():
                self._busy(False)
                self.dot.set("ok" if ok else "err", "done" if ok else "failed")
                self.log.append(ok_msg if ok else f"Exited with code {code}.")
            self.app.dispatch(update)
        return on_done

    def _stop(self):
        self.cal.stop()
        self.log.append("Stop requested\u2026")

    def _close(self):
        try:
            self.cal.stop()
        finally:
            self.app.child_closed("allan")
            self.destroy()
