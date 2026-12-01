"""On-chip (depth) calibration window."""
import tkinter as tk
from tkinter import ttk

from app import config, guides
from app.core.onchip import SPEED_PRESETS, OnChipCalibration
from app.ui.theme import FONTS, PALETTE
from app.ui.widgets import Card, Collapsible, LogView, StatusDot, fill_guide


class OnChipWindow(tk.Toplevel):
    def __init__(self, app):
        super().__init__(app)
        self.app = app
        self.cal = OnChipCalibration(app.hub)

        self.title("On-Chip Depth Calibration")
        self.configure(bg=PALETTE["bg"])
        self.geometry("600x680")
        # Without a floor the expanding Output panel is the first thing the
        # layout steals space from, and it collapses to a sliver.
        self.minsize(560, 600)
        self.protocol("WM_DELETE_WINDOW", self._close)

        root = ttk.Frame(self, style="TFrame")
        root.pack(fill="both", expand=True, padx=16, pady=16)

        ttk.Label(root, text="On-Chip Depth Calibration",
                  style="Title.TLabel").pack(anchor="w")
        ttk.Label(root, style="Muted.TLabel", background=PALETTE["bg"],
                  wraplength=540, justify="left",
                  text="Improves depth accuracy using the camera's internal "
                       "processor. Aim at a plain white wall, \u22651 m away, "
                       "even lighting, no tilt.").pack(anchor="w", pady=(2, 14))
        # Collapsed by default: guidance stays one click away without
        # competing with the log panel for vertical space.
        _g = guides.STEPS["onchip"]
        _how = Collapsible(root, title="How this works")
        _how.pack(fill="x", pady=(0, 12))
        fill_guide(_how.body, what=_g["what"], needs=_g["needs"],
                   produces=_g["produces"], tips=_g["tips"], wrap=520)


        # Controls card -----------------------------------------------------
        ctrl = Card(root, title="Calibration")
        ctrl.pack(fill="x")
        row = ttk.Frame(ctrl.body, style="Surface.TFrame")
        row.pack(fill="x")
        ttk.Label(row, text="Speed", style="Surface.TLabel").pack(side="left")
        self.speed = ttk.Combobox(row, values=list(SPEED_PRESETS.keys()),
                                  state="readonly", width=22)
        self.speed.set("Medium")
        self.speed.pack(side="left", padx=10)

        self.run_btn = ttk.Button(ctrl.body, text="Run Calibration",
                                  style="Accent.TButton", command=self._run)
        self.run_btn.pack(anchor="w", pady=(14, 6))

        self.progress = ttk.Progressbar(ctrl.body, mode="determinate",
                                        style="Accent.Horizontal.TProgressbar",
                                        maximum=100)
        self.progress.pack(fill="x", pady=(6, 4))

        statrow = ttk.Frame(ctrl.body, style="Surface.TFrame")
        statrow.pack(fill="x", pady=(4, 0))
        self.dot = StatusDot(statrow, text="idle", state="idle")
        self.dot.pack(side="left")
        self.health_lbl = ttk.Label(statrow, text="", style="Surface.TLabel",
                                    font=FONTS["body_b"])
        self.health_lbl.pack(side="right")

        # Log ---------------------------------------------------------------
        logcard = Card(root, title="Output")
        logcard.pack(fill="both", expand=True, pady=(14, 0))
        self.log = LogView(logcard.body, height=10)
        self.log.pack(fill="both", expand=True)

    # ----------------------------------------------------------------------
    def _run(self):
        self.run_btn.configure(state="disabled")
        self.progress.configure(value=0)
        self.health_lbl.configure(text="")
        self.dot.set("warn", "running\u2026")
        self.log.append("Starting on-chip calibration\u2026")
        speed = SPEED_PRESETS[self.speed.get()]
        self.cal.run(speed=speed, on_progress=self._on_progress, on_done=self._on_done)

    def _on_progress(self, p):
        self.app.dispatch(lambda: self.progress.configure(value=max(0, min(100, p))))

    def _on_done(self, ok, health, msg):
        def update():
            self.run_btn.configure(state="normal")
            self.progress.configure(value=100 if ok else self.progress["value"])
            if health is not None:
                self.health_lbl.configure(
                    text=f"Health {health:.3f}  (pass < {config.ONCHIP_HEALTH_PASS})",
                    foreground=PALETTE["ok"] if ok else PALETTE["err"])
            self.dot.set("ok" if ok else "err", "passed" if ok else "failed")
            self.log.append(msg)
        self.app.dispatch(update)

    def _close(self):
        try:
            self.cal.cancel()
        finally:
            self.app.child_closed("onchip")
            self.destroy()
