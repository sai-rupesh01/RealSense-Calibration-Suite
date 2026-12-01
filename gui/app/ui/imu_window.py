"""IMU intrinsic calibration window.

Wraps the IMU core and presents the 6-position sequence visually: a big
position badge, the current instruction, and six progress dots that fill as
the camera advances through orientations.
"""
import tkinter as tk
from tkinter import ttk

from app import config, guides
from app.core.imu import ImuCalibration
from app.ui.theme import FONTS, PALETTE
from app.ui.widgets import Card, Collapsible, LogView, StatusDot, fill_guide


class ImuWindow(tk.Toplevel):
    def __init__(self, app):
        super().__init__(app)
        self.app = app
        self.cal = ImuCalibration(app.hub)
        self._current = -1

        self.title("IMU Intrinsic Calibration")
        self.configure(bg=PALETTE["bg"])
        self.geometry("660x780")
        self.minsize(620, 700)
        self.protocol("WM_DELETE_WINDOW", self._close)

        root = ttk.Frame(self, style="TFrame")
        root.pack(fill="both", expand=True, padx=16, pady=16)

        ttk.Label(root, text="IMU Intrinsic Calibration",
                  style="Title.TLabel").pack(anchor="w")
        ttk.Label(root, style="Muted.TLabel", background=PALETTE["bg"],
                  wraplength=600, justify="left",
                  text="Hold the camera still in each of 6 orientations for "
                       "~4 s. Place it on a flat surface; don't let the cable "
                       "tilt it.").pack(anchor="w", pady=(2, 14))
        # Collapsed by default: guidance stays one click away without
        # competing with the log panel for vertical space.
        _g = guides.STEPS["imu"]
        _how = Collapsible(root, title="How this works")
        _how.pack(fill="x", pady=(0, 12))
        fill_guide(_how.body, what=_g["what"], needs=_g["needs"],
                   produces=_g["produces"], tips=_g["tips"], wrap=580)


        # Guidance card -----------------------------------------------------
        guide = Card(root, title="Current Orientation")
        guide.pack(fill="x")

        badge_row = ttk.Frame(guide.body, style="Surface.TFrame")
        badge_row.pack(fill="x")
        self.badge = tk.Canvas(badge_row, width=64, height=64,
                               highlightthickness=0, bg=PALETTE["surface"])
        self._badge_circle = self.badge.create_oval(
            6, 6, 58, 58, fill=PALETTE["surface2"], outline=PALETTE["border"])
        self._badge_text = self.badge.create_text(
            32, 32, text="\u2013", fill=PALETTE["accent"], font=FONTS["badge"])
        self.badge.pack(side="left", padx=(0, 16))

        text_col = ttk.Frame(badge_row, style="Surface.TFrame")
        text_col.pack(side="left", fill="x", expand=True)
        self.pos_title = ttk.Label(text_col, text="Not started",
                                   style="H2.TLabel")
        self.pos_title.pack(anchor="w")
        self.pos_hint = ttk.Label(text_col, text="Press Start to begin.",
                                  style="Muted.TLabel", wraplength=420,
                                  justify="left")
        self.pos_hint.pack(anchor="w", pady=(4, 0))

        # progress dots
        dots = ttk.Frame(guide.body, style="Surface.TFrame")
        dots.pack(fill="x", pady=(16, 0))
        self._dots = []
        for i in range(len(config.IMU_POSITIONS)):
            c = tk.Canvas(dots, width=34, height=24, highlightthickness=0,
                          bg=PALETTE["surface"])
            o = c.create_oval(8, 4, 24, 20, fill=PALETTE["surface2"],
                              outline=PALETTE["border"])
            c.pack(side="left")
            self._dots.append((c, o))

        # Options + controls ------------------------------------------------
        opt = Card(root, title="Options")
        opt.pack(fill="x", pady=(14, 0))
        self.write_var = tk.BooleanVar(value=True)
        ttk.Checkbutton(opt.body, text="Write result to device EEPROM on success",
                        variable=self.write_var).pack(anchor="w")
        self.save_var = tk.BooleanVar(value=False)
        ttk.Checkbutton(opt.body, text="Save raw accel/gyro data to output folder",
                        variable=self.save_var).pack(anchor="w", pady=(6, 0))

        ctl = ttk.Frame(opt.body, style="Surface.TFrame")
        ctl.pack(fill="x", pady=(14, 0))
        self.start_btn = ttk.Button(ctl, text="Start Calibration",
                                    style="Accent.TButton", command=self._start)
        self.start_btn.pack(side="left")
        self.stop_btn = ttk.Button(ctl, text="Stop", style="Danger.TButton",
                                   command=self._stop, state="disabled")
        self.stop_btn.pack(side="left", padx=8)
        self.dot = StatusDot(ctl, text="idle", state="idle")
        self.dot.pack(side="right")

        # Console -----------------------------------------------------------
        logcard = Card(root, title="Script Output")
        logcard.pack(fill="both", expand=True, pady=(14, 0))
        self.log = LogView(logcard.body, height=10)
        self.log.pack(fill="both", expand=True)

    # ----------------------------------------------------------------------
    def _start(self):
        self.start_btn.configure(state="disabled")
        self.stop_btn.configure(state="normal")
        self.dot.set("warn", "running\u2026")
        self._reset_dots()
        self.log.append("Launching IMU calibration\u2026")
        footer = "imu" if self.save_var.get() else ""
        self.cal.run(
            write_to_device=self.write_var.get(),
            save_footer=footer,
            on_line=self._on_line,
            on_orientation=self._on_orientation,
            on_done=self._on_done,
        )

    def _stop(self):
        self.cal.stop()
        self.log.append("Stop requested\u2026")

    def _on_line(self, line):
        self.app.dispatch(lambda: self.log.append(line))

    def _on_orientation(self, idx, label):
        def update():
            if idx == self._current:
                return
            # mark previous as done
            if 0 <= self._current < len(self._dots):
                c, o = self._dots[self._current]
                c.itemconfigure(o, fill=PALETTE["ok"], outline=PALETTE["ok"])
            self._current = idx
            num = idx + 1 if idx >= 0 else "?"
            self.badge.itemconfigure(self._badge_text, text=str(num))
            if 0 <= idx < len(config.IMU_POSITIONS):
                title, hint = config.IMU_POSITIONS[idx]
                self.pos_title.configure(text=f"{num}. {title}")
                self.pos_hint.configure(text=hint)
                c, o = self._dots[idx]
                c.itemconfigure(o, fill=PALETTE["accent"], outline=PALETTE["accent"])
            else:
                self.pos_title.configure(text=label)
                self.pos_hint.configure(text="Hold steady\u2026")
        self.app.dispatch(update)

    def _on_done(self, ok, msg):
        def update():
            self.start_btn.configure(state="normal")
            self.stop_btn.configure(state="disabled")
            self.dot.set("ok" if ok else "err", "done" if ok else "failed")
            if ok:
                for c, o in self._dots:
                    c.itemconfigure(o, fill=PALETTE["ok"], outline=PALETTE["ok"])
            self.log.append(msg)
        self.app.dispatch(update)

    def _reset_dots(self):
        self._current = -1
        self.badge.itemconfigure(self._badge_text, text="\u2013")
        for c, o in self._dots:
            c.itemconfigure(o, fill=PALETTE["surface2"], outline=PALETTE["border"])

    def _close(self):
        try:
            self.cal.stop()
        finally:
            self.app.child_closed("imu")
            self.destroy()
