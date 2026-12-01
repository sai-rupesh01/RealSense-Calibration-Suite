"""A reusable 'pick from /data' control: label + combobox + refresh.

Lists entries from the shared data directory so the user selects inputs by
name. Returns the selected name; callers turn it into a container path with
rosenv.data_path().
"""
import tkinter as tk
from tkinter import ttk

from app.core import rosenv
from app.ui.theme import FONTS, PALETTE


class DataPicker(ttk.Frame):
    """``prefer`` is an ordered tuple of name hints used to pick the default.

    Without it the default is just the alphabetically-first match, which is
    actively misleading when several files share an extension: a folder holding
    both d455_imu_config.yaml (an Allan Variance input) and target.yaml (an
    AprilGrid) would silently preselect the former for *every* yaml field.
    """

    def __init__(self, master, label, patterns=(), dirs_only=False,
                 style_bg="Surface.TFrame", prefer=()):
        super().__init__(master, style=style_bg)
        self.patterns = patterns
        self.dirs_only = dirs_only
        self.prefer = prefer

        ttk.Label(self, text=label, style="Surface.TLabel",
                  font=FONTS["body_b"], width=14).pack(side="left")
        self.var = tk.StringVar()
        self.combo = ttk.Combobox(self, textvariable=self.var, state="readonly",
                                  width=34)
        self.combo.pack(side="left", padx=(4, 6), fill="x", expand=True)
        ttk.Button(self, text="\u21bb", width=3, command=self.refresh).pack(side="left")
        self.refresh()

    def _default(self, items):
        """Best guess for ``items``: first name hint that matches, else the
        first entry. Exact names beat prefixes, prefixes beat substrings, so
        'imu.yaml' wins over 'd455_imu_config.yaml' when both are present."""
        lowered = [(i, i.lower()) for i in items]
        for hint in self.prefer:
            h = hint.lower()
            for test in (lambda n: n == h, lambda n: n.startswith(h),
                         lambda n: h in n):
                for orig, low in lowered:
                    if test(low):
                        return orig
        return items[0] if items else ""

    def refresh(self):
        items = rosenv.list_data(self.patterns, self.dirs_only)
        self.combo["values"] = items
        if self.var.get() not in items:
            self.var.set(self._default(items))

    @property
    def value(self) -> str:
        return self.var.get().strip()
