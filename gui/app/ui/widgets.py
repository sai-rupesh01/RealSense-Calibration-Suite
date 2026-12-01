"""Reusable styled widgets, so the windows stay declarative."""
import tkinter as tk
from tkinter import ttk

from app.ui.theme import FONTS, PALETTE


class Card(ttk.Frame):
    """A padded surface panel with an optional title."""

    def __init__(self, master, title=None, pad=16, **kw):
        super().__init__(master, style="Surface.TFrame", **kw)
        self._inner_pad = pad
        if title:
            head = ttk.Frame(self, style="Surface.TFrame")
            head.pack(fill="x", padx=pad, pady=(pad, 0))
            ttk.Label(head, text=title, style="H2.TLabel").pack(side="left")
        self.body = ttk.Frame(self, style="Surface.TFrame")
        self.body.pack(fill="both", expand=True, padx=pad, pady=pad)


class StatusDot(tk.Canvas):
    """A small colored status indicator with a text label."""

    COLORS = {"ok": PALETTE["ok"], "warn": PALETTE["warn"],
              "err": PALETTE["err"], "idle": PALETTE["muted"]}

    def __init__(self, master, text="", state="idle", bg=None):
        bg = bg or PALETTE["surface"]
        super().__init__(master, height=18, highlightthickness=0, bg=bg)
        self._bg = bg
        self._dot = self.create_oval(3, 4, 13, 14, fill=self.COLORS[state], outline="")
        self._label = self.create_text(20, 9, anchor="w", text=text,
                                       fill=PALETTE["text"], font=FONTS["body"])
        self.configure(width=max(40, 24 + len(text) * 8))

    def set(self, state="idle", text=None):
        self.itemconfigure(self._dot, fill=self.COLORS.get(state, PALETTE["muted"]))
        if text is not None:
            self.itemconfigure(self._label, text=text)
            self.configure(width=max(40, 24 + len(text) * 8))


def section_title(master, text):
    return ttk.Label(master, text=text, style="Title.TLabel")


class Collapsible(ttk.Frame):
    """A disclosure panel: a clickable header that shows or hides its body.

    The calibration windows are already tall, so the per-step explainers ship
    collapsed: the guidance stays one click away instead of permanently
    competing with the log panel for vertical space.
    """

    def __init__(self, master, title="How this works", expanded=False):
        super().__init__(master, style="Surface.TFrame")
        self._title = title
        self._expanded = bool(expanded)

        self._head = ttk.Label(self, style="Link.TLabel", cursor="hand2")
        self._head.pack(anchor="w")
        self._head.bind("<Button-1>", lambda _e: self.toggle())

        self.body = ttk.Frame(self, style="Surface.TFrame")
        self._sync()

    def toggle(self):
        self._expanded = not self._expanded
        self._sync()
        self._resize_toplevel()

    def _sync(self):
        arrow = "▾" if self._expanded else "▸"   # ▾ / ▸
        self._head.configure(text=f"{arrow}  {self._title}")
        if self._expanded:
            self.body.pack(fill="x", pady=(8, 2))
        else:
            self.body.pack_forget()

    def _resize_toplevel(self):
        """Grow the window by however much the body needs, and give it back.

        These windows don't scroll, so without this an expanded explainer
        simply pushes the Run and Output cards off the bottom edge.
        """
        top = self.winfo_toplevel()
        try:
            top.update_idletasks()
            delta = self.body.winfo_reqheight() + 10
            if not self._expanded:
                delta = -delta
            height = top.winfo_height() + delta
            height = max(200, min(height, top.winfo_screenheight() - 80))
            top.geometry(f"{top.winfo_width()}x{height}")
        except Exception:
            pass  # cosmetic only; never break the toggle over it


def fill_guide(parent, what="", needs=(), produces=(), tips=(), wrap=560):
    """Render a What / You need / Produces / Tips explainer into ``parent``.

    Kept as a plain function rather than a widget so each window can drop one
    into an existing card without restructuring its layout.
    """
    def para(text, style="Muted.TLabel", pady=(0, 0)):
        ttk.Label(parent, text=text, style=style, wraplength=wrap,
                  justify="left").pack(anchor="w", pady=pady)

    if what:
        para(what, pady=(0, 6))
    for heading, items in (("You need", needs), ("Produces", produces),
                           ("Tips", tips)):
        if not items:
            continue
        ttk.Label(parent, text=heading, style="GuideHead.TLabel").pack(
            anchor="w", pady=(6, 2))
        for item in items:
            # Bullet in its own column so wrapped lines hang under the text
            # rather than sliding back under the bullet.
            row = ttk.Frame(parent, style="Surface.TFrame")
            row.pack(fill="x", anchor="w")
            ttk.Label(row, text="•", style="Muted.TLabel", width=2).pack(
                side="left", anchor="n")
            ttk.Label(row, text=item, style="Muted.TLabel",
                      wraplength=wrap - 20, justify="left").pack(
                side="left", anchor="w", fill="x", expand=True)


class LogView(ttk.Frame):
    """Read-only scrolling text area with level-colored lines."""

    def __init__(self, master, height=12, font=None, **kw):
        super().__init__(master, **kw)
        font = font or FONTS["mono"]
        # highlightthickness=0: tk.Text draws a 1px focus ring in a light
        # default color, which reads as a bright halo around every log panel.
        self.text = tk.Text(self, height=height, wrap="none", font=font,
                            bg=PALETTE["surface2"], fg=PALETTE["text"],
                            insertbackground=PALETTE["text"], relief="flat",
                            borderwidth=0, highlightthickness=0,
                            padx=10, pady=8)
        ysb = ttk.Scrollbar(self, orient="vertical", command=self.text.yview)
        self.text.configure(yscrollcommand=ysb.set)
        self.text.grid(row=0, column=0, sticky="nsew")
        ysb.grid(row=0, column=1, sticky="ns")
        self.grid_rowconfigure(0, weight=1)
        self.grid_columnconfigure(0, weight=1)

        self.text.tag_configure("ERROR", foreground=PALETTE["err"])
        self.text.tag_configure("WARNING", foreground=PALETTE["warn"])
        self.text.tag_configure("OK", foreground=PALETTE["ok"])
        self.text.tag_configure("muted", foreground=PALETTE["muted"])
        self.text.configure(state="disabled")
        self._max_lines = 5000

    def append(self, line: str):
        tag = ""
        up = line.upper()
        if "ERROR" in up or "FAIL" in up:
            tag = "ERROR"
        elif "WARN" in up:
            tag = "WARNING"
        elif "SUCCESS" in up or "PASSED" in up or "DONE" in up:
            tag = "OK"
        self.text.configure(state="normal")
        self.text.insert("end", line + "\n", tag)
        # Trim to keep memory bounded.
        line_count = int(self.text.index("end-1c").split(".")[0])
        if line_count > self._max_lines:
            self.text.delete("1.0", f"{line_count - self._max_lines}.0")
        self.text.see("end")
        self.text.configure(state="disabled")

    def clear(self):
        self.text.configure(state="normal")
        self.text.delete("1.0", "end")
        self.text.configure(state="disabled")
