"""Calibration guide: what every step does, and what is ready right now.

Two things a newcomer needs that the dashboard can't show: the order the
steps depend on each other in, and which of those inputs already exist in
data/. Both live here so the dashboard stays a launcher.
"""
import tkinter as tk
from tkinter import ttk

from app import guides
from app.core import pipeline
from app.ui.theme import PALETTE
from app.ui.widgets import Card, Collapsible, fill_guide


class GuideWindow(tk.Toplevel):
    def __init__(self, app):
        super().__init__(app)
        self.app = app

        self.title("Calibration Guide")
        self.configure(bg=PALETTE["bg"])
        self.geometry("760x900")
        self.minsize(700, 640)
        self.protocol("WM_DELETE_WINDOW", self._close)

        outer = ttk.Frame(self, style="TFrame")
        outer.pack(fill="both", expand=True, padx=16, pady=16)

        ttk.Label(outer, text="Calibration Guide",
                  style="Title.TLabel").pack(anchor="w")
        ttk.Label(outer, style="Muted.TLabel", background=PALETTE["bg"],
                  wraplength=700, justify="left", text=guides.OVERVIEW).pack(
            anchor="w", pady=(2, 14))

        # Scrollable body: this window is all prose and grows with the step
        # list, so it can't rely on fitting a fixed height.
        canvas = tk.Canvas(outer, bg=PALETTE["bg"], highlightthickness=0,
                           borderwidth=0)
        vsb = ttk.Scrollbar(outer, orient="vertical", command=canvas.yview)
        canvas.configure(yscrollcommand=vsb.set)
        vsb.pack(side="right", fill="y")
        canvas.pack(side="left", fill="both", expand=True)

        body = ttk.Frame(canvas, style="TFrame")
        window = canvas.create_window((0, 0), window=body, anchor="nw")
        body.bind("<Configure>",
                  lambda _e: canvas.configure(scrollregion=canvas.bbox("all")))
        canvas.bind("<Configure>",
                    lambda e: canvas.itemconfigure(window, width=e.width))
        for target in (canvas, body):
            target.bind("<MouseWheel>", self._on_wheel)
            target.bind("<Button-4>", self._on_wheel)
            target.bind("<Button-5>", self._on_wheel)

        # -- readiness -------------------------------------------------------
        self.ready = Card(body, title="What's ready in data/")
        self.ready.pack(fill="x")
        self.rows = ttk.Frame(self.ready.body, style="Surface.TFrame")
        self.rows.pack(fill="x")
        self.next_lbl = ttk.Label(self.ready.body, style="GuideHead.TLabel",
                                  wraplength=650, justify="left")
        self.next_lbl.pack(anchor="w", pady=(10, 0))
        ttk.Button(self.ready.body, text="Refresh",
                   command=self.refresh).pack(anchor="w", pady=(10, 0))

        # -- steps -----------------------------------------------------------
        self._section(body, "On-device — camera hardware, no ROS needed",
                      guides.ON_DEVICE)
        self._section(body, "VIO pipeline — run these in order",
                      guides.PIPELINE)

        self.refresh()

    # ----------------------------------------------------------------------
    def _section(self, parent, heading, keys):
        ttk.Label(parent, text=heading, style="TLabel",
                  font=("", 10, "bold")).pack(anchor="w", pady=(18, 6))
        for key in keys:
            step = guides.STEPS[key]
            card = Card(parent, title=f"{step['stage']}   ·   {step['title']}")
            card.pack(fill="x", pady=(0, 10))
            ttk.Label(card.body, text=step["what"], style="Muted.TLabel",
                      wraplength=640, justify="left").pack(anchor="w")
            more = Collapsible(card.body, title="Details")
            more.pack(fill="x", pady=(8, 0))
            fill_guide(more.body, needs=step["needs"],
                       produces=step["produces"], tips=step["tips"], wrap=620)

    def refresh(self):
        for child in self.rows.winfo_children():
            child.destroy()
        for label, _kind, present, matches, hint in pipeline.status():
            row = ttk.Frame(self.rows, style="Surface.TFrame")
            row.pack(fill="x", pady=2)
            ttk.Label(row, text="✓" if present else "○",
                      style="Ok.TLabel" if present else "Missing.TLabel",
                      width=2).pack(side="left")
            ttk.Label(row, text=label, style="Surface.TLabel",
                      width=26).pack(side="left")
            detail = ", ".join(matches[:3]) + ("…" if len(matches) > 3 else "")
            ttk.Label(row, text=detail if present else hint,
                      style="Ok.TLabel" if present else "Missing.TLabel",
                      wraplength=380, justify="left").pack(side="left")
        self.next_lbl.configure(text=pipeline.next_step())

    def _on_wheel(self, event):
        widget = event.widget
        canvas = widget if isinstance(widget, tk.Canvas) else widget.master
        if not isinstance(canvas, tk.Canvas):
            return
        delta = -1 if getattr(event, "num", None) == 4 or event.delta > 0 else 1
        canvas.yview_scroll(delta, "units")

    def _close(self):
        self.app.child_closed("guide")
        self.destroy()
