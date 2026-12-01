"""Live preview panel.

Shows the RealSense color stream. Frames arrive on a background thread from
CameraHub; we marshal them to the Tk main thread via the app dispatcher and
keep a reference to the PhotoImage so it isn't garbage-collected.
"""
import tkinter as tk
from tkinter import ttk

from app import config
from app.ui.theme import FONTS, PALETTE
from app.ui.widgets import StatusDot

try:
    from PIL import Image, ImageTk
    PIL_OK = True
except Exception:
    PIL_OK = False


class PreviewPanel(ttk.Frame):
    def __init__(self, master, app):
        super().__init__(master, style="Surface.TFrame")
        self.app = app
        self.hub = app.hub
        self._photo = None
        self._running = False

        pad = 14
        head = ttk.Frame(self, style="Surface.TFrame")
        head.pack(fill="x", padx=pad, pady=(pad, 8))
        ttk.Label(head, text="Live Preview", style="H2.TLabel").pack(side="left")
        self.dot = StatusDot(head, text="stopped", state="idle")
        self.dot.pack(side="right")

        self.canvas = tk.Label(self, bg="#000000", text="No stream",
                               fg=PALETTE["muted"], font=FONTS["body"])
        self.canvas.pack(fill="both", expand=True, padx=pad)

        btns = ttk.Frame(self, style="Surface.TFrame")
        btns.pack(fill="x", padx=pad, pady=pad)
        self.toggle_btn = ttk.Button(btns, text="Start Preview",
                                     style="Accent.TButton", command=self.toggle)
        self.toggle_btn.pack(side="left")

    # ----------------------------------------------------------------------
    def toggle(self):
        if self._running:
            self.stop()
        else:
            self.start()

    def start(self):
        if not PIL_OK:
            self.canvas.configure(text="Pillow not installed", image="")
            return
        ok = self.hub.start_preview(
            self._on_frame, config.PREVIEW_WIDTH, config.PREVIEW_HEIGHT,
            config.PREVIEW_FPS)
        if ok:
            self._running = True
            self.toggle_btn.configure(text="Stop Preview")
            self.dot.set("ok", "streaming")
        else:
            self.dot.set("err", "unavailable")
            self.canvas.configure(text="Camera busy or not found")

    def stop(self):
        self.hub.stop_preview()
        self._running = False
        self.toggle_btn.configure(text="Start Preview")
        self.dot.set("idle", "stopped")
        self.canvas.configure(image="", text="No stream")
        self._photo = None

    # called from background thread
    def _on_frame(self, rgb):
        self.app.dispatch(lambda: self._render(rgb))

    def _render(self, rgb):
        if not self._running:
            return
        try:
            w = max(self.canvas.winfo_width(), 100)
            h = max(self.canvas.winfo_height(), 100)
            img = Image.fromarray(rgb)
            img.thumbnail((w, h))
            self._photo = ImageTk.PhotoImage(img)
            self.canvas.configure(image=self._photo, text="")
        except Exception:
            pass
