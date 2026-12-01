"""Debug / diagnostics window.

Two tabs:
  * Logs     \u2014 every record from the app's logging system, live.
  * Terminal \u2014 a real shell inside the container for quick debugging.

Plus a quick-actions bar for common diagnostics (enumerate devices, lsusb).
"""
import subprocess
import threading

import tkinter as tk
from tkinter import ttk

from app.core.logger import LOG_QUEUE, log_external
from app.ui.terminal import TerminalWidget
from app.ui.theme import PALETTE
from app.ui.widgets import LogView


class DebugWindow(tk.Toplevel):
    def __init__(self, app):
        super().__init__(app)
        self.app = app
        self.title("Diagnostics & Logs")
        self.configure(bg=PALETTE["bg"])
        self.geometry("860x620")
        self.minsize(720, 500)
        self.protocol("WM_DELETE_WINDOW", self._close)

        root = ttk.Frame(self, style="TFrame")
        root.pack(fill="both", expand=True, padx=12, pady=12)

        # Quick actions -----------------------------------------------------
        bar = ttk.Frame(root, style="TFrame")
        bar.pack(fill="x", pady=(0, 10))
        ttk.Label(bar, text="Quick diagnostics:", style="TLabel").pack(side="left")
        ttk.Button(bar, text="Enumerate devices",
                   command=self._enumerate).pack(side="left", padx=6)
        ttk.Button(bar, text="lsusb",
                   command=lambda: self._run_cmd(["lsusb"])).pack(side="left", padx=6)
        ttk.Button(bar, text="Clear logs", command=self._clear).pack(side="right")

        # Tabs --------------------------------------------------------------
        nb = ttk.Notebook(root)
        nb.pack(fill="both", expand=True)

        logs_tab = ttk.Frame(nb, style="TFrame")
        self.logview = LogView(logs_tab, height=20)
        self.logview.pack(fill="both", expand=True, padx=2, pady=2)
        nb.add(logs_tab, text="Logs")

        term_tab = ttk.Frame(nb, style="TFrame")
        self.terminal = TerminalWidget(term_tab, app)
        self.terminal.pack(fill="both", expand=True, padx=2, pady=2)
        nb.add(term_tab, text="Terminal")

        self._draining = True
        self._drain_logs()

    # ----------------------------------------------------------------------
    def _drain_logs(self):
        if not self._draining:
            return
        drained = 0
        try:
            while drained < 200:
                line = LOG_QUEUE.get_nowait()
                self.logview.append(line)
                drained += 1
        except Exception:
            pass
        self.after(120, self._drain_logs)

    def _enumerate(self):
        self.logview.append("$ enumerate RealSense devices")

        def work():
            from app.core.device import RS_AVAILABLE
            if not RS_AVAILABLE:
                log_external("pyrealsense2 not available in this environment.")
                return
            infos = self.app.hub.list_all()
            if not infos:
                log_external("No RealSense devices detected.")
            for i, d in enumerate(infos):
                log_external(f"[{i}] {d}")

        threading.Thread(target=work, daemon=True).start()

    def _run_cmd(self, cmd):
        self.logview.append(f"$ {' '.join(cmd)}")

        def work():
            try:
                out = subprocess.run(cmd, capture_output=True, text=True, timeout=30)
                for line in (out.stdout + out.stderr).splitlines():
                    log_external(line)
            except FileNotFoundError:
                log_external(f"{cmd[0]}: not found in container")
            except Exception as exc:
                log_external(f"error: {exc}")

        threading.Thread(target=work, daemon=True).start()

    def _clear(self):
        self.logview.clear()

    def _close(self):
        self._draining = False
        try:
            self.terminal.shutdown()
        finally:
            self.app.child_closed("debug")
            self.destroy()
