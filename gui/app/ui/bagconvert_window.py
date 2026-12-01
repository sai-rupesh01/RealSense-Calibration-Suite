"""ROS2 -> ROS1 bag conversion window.

Bridges the gap between how you record (ROS2, via the RealSense wrapper) and
what Kalibr reads (ROS1 .bag), so steps 2 and 3 no longer need a detour
through a host terminal.
"""
import tkinter as tk
from tkinter import ttk

from app import config, guides
from app.core import bagconvert
from app.core.bagconvert import BagConverter
from app.ui.data_picker import DataPicker
from app.ui.theme import PALETTE
from app.ui.widgets import Card, Collapsible, LogView, StatusDot, fill_guide


class BagConvertWindow(tk.Toplevel):
    def __init__(self, app):
        super().__init__(app)
        self.app = app
        self.cal = BagConverter()
        self._dst_edited = False

        self.title("ROS2 → ROS1 Bag Converter")
        self.configure(bg=PALETTE["bg"])
        self.geometry("720x860")
        self.minsize(680, 720)
        self.protocol("WM_DELETE_WINDOW", self._close)

        root = ttk.Frame(self, style="TFrame")
        root.pack(fill="both", expand=True, padx=16, pady=16)

        ttk.Label(root, text="ROS2 → ROS1 Bag Converter",
                  style="Title.TLabel").pack(anchor="w")
        ttk.Label(root, style="Muted.TLabel", background=PALETTE["bg"],
                  wraplength=640, justify="left",
                  text="Kalibr is ROS1-only, but the RealSense wrapper records "
                       "ROS2 bags. Convert here and the .bag shows up in both "
                       "Kalibr windows. Allan Variance uses the ROS2 bag "
                       "directly and needs no conversion.").pack(
            anchor="w", pady=(2, 14))
        # Collapsed by default: guidance stays one click away without
        # competing with the log panel for vertical space.
        _g = guides.STEPS["bagconvert"]
        _how = Collapsible(root, title="How this works")
        _how.pack(fill="x", pady=(0, 12))
        fill_guide(_how.body, what=_g["what"], needs=_g["needs"],
                   produces=_g["produces"], tips=_g["tips"], wrap=620)


        # Inputs ------------------------------------------------------------
        inp = Card(root, title="Input")
        inp.pack(fill="x")
        self.src = DataPicker(inp.body, "ROS2 bag", dirs_only=True)
        self.src.pack(fill="x", pady=4)
        self.src.var.trace_add("write", self._on_src_change)

        self.topics_lbl = ttk.Label(inp.body, style="Muted.TLabel",
                                    wraplength=600, justify="left", text="")
        self.topics_lbl.pack(anchor="w", pady=(6, 0))

        # Output ------------------------------------------------------------
        out = Card(root, title="Output")
        out.pack(fill="x", pady=(14, 0))
        row = ttk.Frame(out.body, style="Surface.TFrame")
        row.pack(fill="x", pady=3)
        ttk.Label(row, text="ROS1 .bag", style="Surface.TLabel",
                  width=14).pack(side="left")
        self.dst_var = tk.StringVar()
        dst_entry = ttk.Entry(row, textvariable=self.dst_var)
        dst_entry.pack(side="left", fill="x", expand=True, padx=(4, 0))
        dst_entry.bind("<Key>", lambda e: setattr(self, "_dst_edited", True))

        trow = ttk.Frame(out.body, style="Surface.TFrame")
        trow.pack(fill="x", pady=(8, 0))
        ttk.Label(trow, text="typestore", style="Surface.TLabel",
                  width=14).pack(side="left")
        self.typestore = ttk.Combobox(trow, values=list(config.BAG_TYPESTORES),
                                      state="readonly", width=18)
        self.typestore.set(config.BAG_TYPESTORE_DEFAULT)
        self.typestore.pack(side="left", padx=(4, 0))

        self.overwrite = tk.BooleanVar(value=False)
        ttk.Checkbutton(out.body, text="Overwrite if the .bag already exists",
                        variable=self.overwrite).pack(anchor="w", pady=(10, 0))
        ttk.Label(out.body, style="Muted.TLabel", wraplength=600,
                  justify="left",
                  text="typestore is only a fallback for bags that don't carry "
                       "their own message definitions — set it to the distro "
                       "you recorded on. Written to /data next to the source.").pack(
            anchor="w", pady=(8, 0))

        # Run ---------------------------------------------------------------
        ctl = Card(root, title="Run")
        ctl.pack(fill="x", pady=(14, 0))
        brow = ttk.Frame(ctl.body, style="Surface.TFrame")
        brow.pack(fill="x")
        self.run_btn = ttk.Button(brow, text="Convert → ROS1",
                                  style="Accent.TButton", command=self._convert)
        self.run_btn.pack(side="left")
        self.verify_btn = ttk.Button(brow, text="Verify (rosbag info)",
                                     command=self._verify)
        self.verify_btn.pack(side="left", padx=8)
        self.stop_btn = ttk.Button(brow, text="Stop", style="Danger.TButton",
                                   command=self._stop, state="disabled")
        self.stop_btn.pack(side="left")
        self.dot = StatusDot(brow, text="idle", state="idle")
        self.dot.pack(side="right")
        ttk.Label(ctl.body, style="Muted.TLabel", wraplength=600,
                  justify="left",
                  text="Large bags take a while — every message is rewritten. "
                       "Verify runs ROS1's own rosbag info in the kalibr "
                       "container, so it shows exactly what Kalibr will see.").pack(
            anchor="w", pady=(8, 0))

        logcard = Card(root, title="Output")
        logcard.pack(fill="both", expand=True, pady=(14, 0))
        self.log = LogView(logcard.body, height=10)
        self.log.pack(fill="both", expand=True)

        self._on_src_change()

    # ----------------------------------------------------------------------
    def _on_src_change(self, *_):
        """Keep the output name in step with the source until it's hand-edited."""
        src = self.src.value
        if src and not self._dst_edited:
            self.dst_var.set(bagconvert.suggest_output(src))
        if not src:
            self.topics_lbl.configure(text="")
            return
        if not bagconvert.is_ros2_bag(src):
            self.topics_lbl.configure(
                text=f"'{src}' has no metadata.yaml, so it is not a ROS2 bag.")
            return
        topics = bagconvert.bag_topics(src)
        self.topics_lbl.configure(
            text=("Topics: " + ", ".join(topics)) if topics
            else "No topics found in metadata.yaml.")

    def _busy(self, busy):
        state = "disabled" if busy else "normal"
        self.run_btn.configure(state=state)
        self.verify_btn.configure(state=state)
        self.stop_btn.configure(state="normal" if busy else "disabled")

    def _convert(self):
        src, dst = self.src.value, self.dst_var.get().strip()
        if not src or not dst:
            self.log.append("ERROR: pick a ROS2 bag and name the output .bag.")
            return
        if not bagconvert.is_ros2_bag(src):
            self.log.append(
                f"ERROR: '{src}' is not a ROS2 bag (no metadata.yaml inside). "
                "Pick the recording folder itself, not its parent.")
            return
        if not dst.endswith(".bag"):
            # rosbags picks the output format from the extension.
            dst += ".bag"
            self.dst_var.set(dst)
        self._busy(True)
        self.dot.set("warn", "converting…")
        self.log.append(f"Converting '{src}' → '{dst}'…")
        self.cal.convert(
            src, dst, self.typestore.get(), self.overwrite.get(),
            on_line=lambda s: self.app.dispatch(lambda: self.log.append(s)),
            on_done=self._done_factory(
                f"Converted. '{dst}' is now in /data — hit ↻ in the Kalibr "
                "windows to pick it up."))

    def _verify(self):
        dst = self.dst_var.get().strip()
        if not dst:
            self.log.append("ERROR: name the .bag to inspect.")
            return
        self._busy(True)
        self.dot.set("warn", "reading…")
        self.log.append(f"rosbag info on '{dst}'…")
        self.cal.verify(
            dst,
            on_line=lambda s: self.app.dispatch(lambda: self.log.append(s)),
            on_done=self._done_factory("Done. Check the topics above match "
                                       "what camchain/imu.yaml expect."))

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
        self.log.append("Stop requested…")

    def _close(self):
        try:
            self.cal.stop()
        finally:
            self.app.child_closed("bagconvert")
            self.destroy()
