"""A real, PTY-backed terminal embedded in a Tk Text widget.

Spawns a shell in a pseudo-terminal so you can run commands
(rs-enumerate-devices, lsusb, dmesg, etc.) without leaving the GUI. ANSI
escape handling is intentionally minimal \u2014 enough for everyday debugging,
not a full VT100. For heavy terminal work, use a host shell.
"""
import os
import pty
import re
import select
import signal
import struct
import threading

import tkinter as tk
from tkinter import ttk

try:
    import fcntl
    import termios
    HAVE_TERMIOS = True
except Exception:
    HAVE_TERMIOS = False

from app import config
from app.ui.theme import FONTS, PALETTE

_ANSI_RE = re.compile(r"\x1b\[[0-9;?]*[A-Za-z]|\x1b\][^\x07]*\x07|\x1b[=>]")

# Write cursor. The shell moves it around with \b and \r, so output can't
# simply be appended at "end".
_CUR = "cur"

_KEYSYM_BYTES = {
    "Return": b"\r",
    "BackSpace": b"\x7f",
    "Tab": b"\t",
    "Escape": b"\x1b",
    "Up": b"\x1b[A",
    "Down": b"\x1b[B",
    "Right": b"\x1b[C",
    "Left": b"\x1b[D",
    "Home": b"\x1b[H",
    "End": b"\x1b[F",
    "Delete": b"\x1b[3~",
}


class TerminalWidget(ttk.Frame):
    def __init__(self, master, app):
        super().__init__(master, style="TFrame")
        self.app = app
        self._fd = None
        self._pid = None
        self._reader = None
        self._alive = False

        self.text = tk.Text(self, wrap="char", font=FONTS["mono"],
                            bg="#0a0e14", fg="#c7d0d9", insertbackground="#c7d0d9",
                            relief="flat", borderwidth=0, highlightthickness=0,
                            padx=8, pady=6)
        ysb = ttk.Scrollbar(self, orient="vertical", command=self.text.yview)
        self.text.configure(yscrollcommand=ysb.set)
        self.text.grid(row=0, column=0, sticky="nsew")
        ysb.grid(row=0, column=1, sticky="ns")
        self.grid_rowconfigure(0, weight=1)
        self.grid_columnconfigure(0, weight=1)

        # Right gravity (the default) keeps the mark after inserted text, so
        # it advances like a real cursor.
        self.text.mark_set(_CUR, "1.0")
        self.text.mark_gravity(_CUR, "right")

        self.text.bind("<Key>", self._on_key)
        self.text.bind("<Control-c>", lambda e: self._send(b"\x03") or "break")
        self.text.bind("<Control-d>", lambda e: self._send(b"\x04") or "break")
        self.text.bind("<Control-l>", lambda e: self._send(b"\x0c") or "break")
        self.text.bind("<<Paste>>", self._on_paste)

        self.start()

    # ----------------------------------------------------------------------
    def start(self):
        if self._alive:
            return
        pid, fd = pty.fork()
        if pid == 0:  # child
            env = os.environ.copy()
            env["TERM"] = "xterm-256color"
            shell = config.SHELL if os.path.exists(config.SHELL) else "/bin/sh"
            try:
                os.execvpe(shell, [shell], env)
            except Exception:
                os._exit(1)
        else:  # parent
            self._pid = pid
            self._fd = fd
            self._alive = True
            self._set_size(24, 80)
            self._reader = threading.Thread(target=self._read_loop, daemon=True)
            self._reader.start()

    def _set_size(self, rows, cols):
        if not HAVE_TERMIOS or self._fd is None:
            return
        try:
            fcntl.ioctl(self._fd, termios.TIOCSWINSZ,
                        struct.pack("HHHH", rows, cols, 0, 0))
        except Exception:
            pass

    def _read_loop(self):
        while self._alive:
            try:
                r, _, _ = select.select([self._fd], [], [], 0.2)
            except Exception:
                break
            if not r:
                continue
            try:
                data = os.read(self._fd, 4096)
            except OSError:
                break
            if not data:
                break
            text = _ANSI_RE.sub("", data.decode("utf-8", errors="replace"))
            self.app.dispatch(lambda t=text: self._write(t))
        self._alive = False

    def _write(self, text):
        """Act on terminal control characters instead of printing them.

        A shell erases one character by sending "\\b \\b" - back up, overwrite
        with a space, back up again. Inserting that verbatim is why every
        BackSpace used to leave a stray glyph behind. Likewise \\r has to
        return to the start of the line so progress output overwrites itself
        rather than stacking up, and the remaining control bytes (bell and
        friends) are dropped rather than drawn as boxes.
        """
        t = self.text
        for ch in text:
            if ch == "\r":
                t.mark_set(_CUR, f"{_CUR} linestart")
            elif ch == "\n":
                t.mark_set(_CUR, f"{_CUR} lineend")
                t.insert(_CUR, "\n")
            elif ch == "\b":
                if t.compare(_CUR, ">", f"{_CUR} linestart"):
                    t.mark_set(_CUR, f"{_CUR} -1c")
            elif ch == "\t":
                t.insert(_CUR, "    ")
            elif ch < " " or ch == "\x7f":
                continue
            else:
                # Overwrite, so a cursor that backed up replaces what it
                # moved over instead of pushing it along.
                if t.compare(_CUR, "<", f"{_CUR} lineend"):
                    t.delete(_CUR, f"{_CUR} +1c")
                t.insert(_CUR, ch)
        t.see(_CUR)

    def _send(self, data: bytes):
        if self._fd is not None and self._alive:
            try:
                os.write(self._fd, data)
            except OSError:
                pass

    def _on_key(self, event):
        if event.keysym in _KEYSYM_BYTES:
            self._send(_KEYSYM_BYTES[event.keysym])
            return "break"
        if event.char and event.char.isprintable():
            self._send(event.char.encode("utf-8"))
            return "break"
        if event.char in ("\r", "\n"):
            self._send(b"\r")
            return "break"
        # Ignore pure modifiers etc.
        return "break"

    def _on_paste(self, event):
        try:
            clip = self.clipboard_get()
            self._send(clip.encode("utf-8"))
        except Exception:
            pass
        return "break"

    def shutdown(self):
        self._alive = False
        if self._pid:
            try:
                os.kill(self._pid, signal.SIGTERM)
            except Exception:
                pass
        if self._fd is not None:
            try:
                os.close(self._fd)
            except Exception:
                pass
