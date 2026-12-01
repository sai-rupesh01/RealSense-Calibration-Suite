"""Visual theme.

A cohesive dark palette plus ttk style configuration. Import ``PALETTE`` for
raw colors and call ``apply_theme(root)`` once at startup. Everything else in
the UI pulls colors/fonts from here so restyling is a one-file change.
"""
import tkinter as tk
import tkinter.font as tkfont
from tkinter import ttk

PALETTE = {
    "bg":        "#0d1117",  # window background
    "surface":   "#161b22",  # cards / panels
    "surface2":  "#1c232d",  # nested / inputs
    "border":    "#2a313c",
    "text":      "#e6edf3",
    "muted":     "#8b949e",
    "accent":    "#1f8fff",  # Intel-ish blue
    "accent_d":  "#1668c4",
    "ok":        "#3fb950",
    "warn":      "#d29922",
    "err":       "#f85149",
}

FONTS = {}


def _pick_family(root, candidates):
    available = set(tkfont.families(root))
    for c in candidates:
        if c in available:
            return c
    return candidates[-1]


def apply_theme(root: tk.Tk):
    p = PALETTE
    body = _pick_family(root, ["Inter", "Segoe UI", "DejaVu Sans", "Helvetica"])
    mono = _pick_family(root, ["JetBrains Mono", "DejaVu Sans Mono", "Courier"])

    FONTS["body"] = (body, 10)
    FONTS["body_b"] = (body, 10, "bold")
    FONTS["small"] = (body, 9)
    FONTS["small_b"] = (body, 9, "bold")
    FONTS["title"] = (body, 16, "bold")
    FONTS["h2"] = (body, 12, "bold")
    FONTS["mono"] = (mono, 10)
    FONTS["badge"] = (body, 22, "bold")

    root.configure(bg=p["bg"])

    style = ttk.Style(root)
    style.theme_use("clam")

    style.configure(".", background=p["bg"], foreground=p["text"],
                    fieldbackground=p["surface2"], font=FONTS["body"],
                    borderwidth=0, focuscolor=p["accent"])

    style.configure("TFrame", background=p["bg"])
    style.configure("Surface.TFrame", background=p["surface"])
    style.configure("Surface2.TFrame", background=p["surface2"])

    style.configure("TLabel", background=p["bg"], foreground=p["text"])
    style.configure("Surface.TLabel", background=p["surface"], foreground=p["text"])
    style.configure("Muted.TLabel", background=p["surface"], foreground=p["muted"],
                    font=FONTS["small"])
    style.configure("Title.TLabel", background=p["bg"], foreground=p["text"],
                    font=FONTS["title"])
    style.configure("H2.TLabel", background=p["surface"], foreground=p["text"],
                    font=FONTS["h2"])
    # Clickable disclosure header for the "How this works" explainers.
    style.configure("Link.TLabel", background=p["surface"],
                    foreground=p["accent"], font=FONTS["small_b"])
    # Sub-headings inside an explainer ("You need", "Produces", ...).
    style.configure("GuideHead.TLabel", background=p["surface"],
                    foreground=p["text"], font=FONTS["small_b"])
    style.configure("Ok.TLabel", background=p["surface"], foreground=p["ok"],
                    font=FONTS["small"])
    style.configure("Missing.TLabel", background=p["surface"],
                    foreground=p["muted"], font=FONTS["small"])

    # Buttons --------------------------------------------------------------
    style.configure("TButton", background=p["surface2"], foreground=p["text"],
                    font=FONTS["body_b"], padding=(14, 9), borderwidth=0)
    style.map("TButton",
              background=[("active", p["border"]), ("disabled", p["surface"])],
              foreground=[("disabled", p["muted"])])

    style.configure("Accent.TButton", background=p["accent"], foreground="#ffffff",
                    font=FONTS["body_b"], padding=(16, 10))
    style.map("Accent.TButton",
              background=[("active", p["accent_d"]), ("disabled", p["surface2"])],
              foreground=[("disabled", p["muted"])])

    style.configure("Danger.TButton", background="#3a1d20", foreground=p["err"],
                    padding=(12, 8))
    style.map("Danger.TButton", background=[("active", "#4a2327")])

    # Inputs ---------------------------------------------------------------
    # clam draws input frames from bordercolor/lightcolor/darkcolor, and those
    # default to light greys. Left alone they ring every entry, combobox and
    # scrollbar with a bright halo on our dark surfaces.
    for w in ("TCombobox", "TEntry", "TSpinbox", "TScrollbar", "TCheckbutton"):
        style.configure(w, bordercolor=p["border"],
                        lightcolor=p["surface2"], darkcolor=p["surface2"])

    style.configure("TCombobox", fieldbackground=p["surface2"],
                    background=p["surface2"], foreground=p["text"],
                    arrowcolor=p["text"], padding=6, arrowsize=18)
    # Every picker is state="readonly", and readonly is a ttk STATE, so plain
    # configure() never reaches it: without these maps the field falls back to
    # clam's light default and renders pale grey with washed-out text.
    style.map("TCombobox",
              fieldbackground=[("readonly", p["surface2"]),
                               ("disabled", p["surface"])],
              background=[("readonly", p["surface2"]),
                          ("active", p["surface2"])],
              foreground=[("readonly", p["text"]), ("disabled", p["muted"])],
              # readonly text is drawn "selected"; without these it inverts.
              selectbackground=[("readonly", p["surface2"])],
              selectforeground=[("readonly", p["text"])],
              arrowcolor=[("disabled", p["muted"])])

    # The dropdown list is a classic Tk listbox, not ttk, so it only honours
    # the option database.
    root.option_add("*TCombobox*Listbox.background", p["surface2"])
    root.option_add("*TCombobox*Listbox.foreground", p["text"])
    root.option_add("*TCombobox*Listbox.selectBackground", p["accent"])
    root.option_add("*TCombobox*Listbox.selectForeground", "#ffffff")
    root.option_add("*TCombobox*Listbox.font", FONTS["body"])

    # indicatormargin is what puts space between the box and its label. clam's
    # default butts them together, so the tick and the text read as one smudge.
    style.configure("TCheckbutton", background=p["surface"], foreground=p["text"],
                    padding=(2, 5), indicatormargin=(0, 0, 9, 0),
                    indicatorbackground=p["surface2"],
                    indicatorforeground=p["accent"], focusthickness=0)
    style.map("TCheckbutton",
              background=[("active", p["surface"])],
              indicatorbackground=[("selected", p["accent"]),
                                   ("active", p["border"]),
                                   ("!selected", p["surface2"])],
              indicatorforeground=[("selected", "#ffffff")])

    style.configure("TEntry", fieldbackground=p["surface2"], foreground=p["text"],
                    insertcolor=p["text"], padding=6)
    style.map("TEntry", bordercolor=[("focus", p["accent"])])

    # Scrollbars -----------------------------------------------------------
    # Unstyled these render as bright white bars beside every log panel. The
    # thumb needs to sit clearly above the trough, though -- matching it to a
    # surface color makes the scrollbar invisible rather than merely quiet.
    style.configure("TScrollbar", background="#3a4351",
                    troughcolor=p["surface2"], arrowcolor=p["muted"],
                    borderwidth=0, relief="flat")
    style.map("TScrollbar",
              background=[("active", "#4b5665"), ("disabled", p["surface2"])],
              arrowcolor=[("disabled", p["surface2"])])

    # Progress bar ---------------------------------------------------------
    style.configure("Accent.Horizontal.TProgressbar",
                    background=p["accent"], troughcolor=p["surface2"],
                    bordercolor=p["border"], lightcolor=p["accent"],
                    darkcolor=p["accent"], borderwidth=0, thickness=10)

    # Notebook -------------------------------------------------------------
    style.configure("TNotebook", background=p["bg"], borderwidth=0,
                    bordercolor=p["border"], lightcolor=p["bg"],
                    darkcolor=p["bg"])
    style.configure("TNotebook.Tab", background=p["surface"], foreground=p["muted"],
                    padding=(16, 8), font=FONTS["body_b"], borderwidth=0,
                    bordercolor=p["border"], lightcolor=p["surface"],
                    darkcolor=p["surface"])
    # No expand override here: clam lifts the selected tab by default, and
    # zeroing it makes the *inactive* tab look like the raised one.
    style.map("TNotebook.Tab",
              background=[("selected", p["surface2"])],
              foreground=[("selected", p["text"])],
              lightcolor=[("selected", p["surface2"])])

    return style
