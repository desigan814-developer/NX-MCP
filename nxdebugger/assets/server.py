"""
NX live-debug server (Python).  RUN THIS INSIDE NX via the Journal Player:
    Tools -> Journal -> Play... -> select this file.

It opens a localhost socket server and, for every snippet it receives, runs the
code on NX's MAIN THREAD (so all NXOpen calls are legal), captures stdout +
exceptions, and sends the result back. This lets an external driver (VS Code /
Copilot via the nx-eval client) iterate on NXOpen code with NO copy-paste.

State is PERSISTENT across calls: variables you set in one snippet are visible
in the next (it is a REPL). ``theSession``, ``theUF`` and ``NXOpen`` are
pre-seeded in the namespace.

Protocol (newline-delimited JSON, one object per line):
    driver -> NX : {"code": "<python source>"}      # run a snippet
                   {"cmd": "ping"}                    # health check
                   {"cmd": "reset"}                   # clear the REPL namespace
                   {"cmd": "screenshot", "path": ...}  # capture graphics window
                   {"cmd": "stop"}                    # shut the server down
    NX -> driver : {"ok": bool, "stdout": str, "error": str}

NOTE: this runs on NX's main (UI) thread. To keep NX responsive while it waits
for the next snippet, the loop is NON-BLOCKING (select with a short timeout) and
pumps the Windows message queue in the idle gaps, so you can rotate/zoom/click
between calls. Executing a snippet still briefly blocks the UI (expected).
Send {"cmd":"stop"} (nx-eval --stop) to return NX to normal.

The listen port defaults to 5601 but can be overridden with the NX_REPL_PORT
environment variable (set it before launching NX if you run multiple sessions).

Only stdlib + NXOpen are used (NX embeds CPython, no extra deps).
"""

import contextlib
import ctypes
import io
import json
import os
import select
import socket
import tempfile
import traceback
from ctypes import wintypes

import NXOpen
import NXOpen.UF

HOST = "127.0.0.1"
PORT = int(os.environ.get("NX_REPL_PORT", "5601"))

theSession = NXOpen.Session.GetSession()
theUF = NXOpen.UF.UFSession.GetUFSession()
# The Listing Window is intentionally NOT opened: popping it in front of the
# graphics window every run is distracting. Progress is shown on the NX status
# bar instead (see _log), so the user's model view is never covered.


def _log(msg):
    """Show a short progress message on the NX status bar (best-effort)."""
    try:
        theUF.Ui.SetStatus(str(msg))
    except Exception:
        pass


# --- Keep NX's UI alive while we idle-wait on the socket ------------------
# The journal runs on NX's main thread, so we must drain the thread's Windows
# message queue ourselves; otherwise NX shows "Not Responding" between calls.
try:
    _user32 = ctypes.windll.user32
    _PM_REMOVE = 0x0001

    class _MSG(ctypes.Structure):
        _fields_ = [
            ("hwnd", wintypes.HWND),
            ("message", wintypes.UINT),
            ("wParam", wintypes.WPARAM),
            ("lParam", wintypes.LPARAM),
            ("time", wintypes.DWORD),
            ("pt_x", wintypes.LONG),
            ("pt_y", wintypes.LONG),
        ]

except Exception:  # noqa: BLE001 - non-Windows or no user32; pump becomes a no-op
    _user32 = None


def _pump_messages():
    """Process all pending Windows messages so NX stays responsive."""
    if _user32 is None:
        return
    msg = _MSG()
    while _user32.PeekMessageW(ctypes.byref(msg), None, 0, 0, _PM_REMOVE):
        _user32.TranslateMessage(ctypes.byref(msg))
        _user32.DispatchMessageW(ctypes.byref(msg))


def _fresh_namespace():
    return {
        "__name__": "__nx_debug__",
        "NXOpen": NXOpen,
        "theSession": theSession,
        "theUF": theUF,
    }


_ns = _fresh_namespace()


def _run_snippet(code):
    """Exec code in the persistent namespace; return (ok, stdout, error)."""
    buf = io.StringIO()
    try:
        with contextlib.redirect_stdout(buf):
            exec(code, _ns)  # noqa: S102 - deliberate dev REPL
        return True, buf.getvalue(), ""
    except Exception:  # noqa: BLE001
        return False, buf.getvalue(), traceback.format_exc()


_IMG_FORMATS = {
    ".png": "PNG",
    ".jpg": "JPEG",
    ".jpeg": "JPEG",
    ".bmp": "BMP",
    ".tif": "TIFF",
    ".tiff": "TIFF",
    ".gif": "GIF",
}


def _screenshot(path):
    """Capture the current NX graphics window to an image file.

    Captures the view exactly as shown (no auto-fit), so it is a faithful
    screenshot the caller can look at to decide what to do next.
    """
    if not path:
        path = os.path.join(tempfile.gettempdir(), "nx_screenshot.png")
    ext = os.path.splitext(path)[1].lower()
    fmt = getattr(theUF.Disp.ImageFormat, _IMG_FORMATS.get(ext, "PNG"))
    try:
        theUF.Disp.CreateImage(path, fmt, theUF.Disp.BackgroundColor.ORIGINAL)
        return True, "saved %s" % path, ""
    except Exception:  # noqa: BLE001
        return False, "", traceback.format_exc()


def _summarize(code):
    """First non-empty, non-comment line of a snippet, for the status bar."""
    for line in code.splitlines():
        s = line.strip()
        if s and not s.startswith("#"):
            return s[:60] + ("…" if len(s) > 60 else "")
    return "(snippet)"


def _handle_message(msg):
    """Return (reply_dict, keep_running)."""
    cmd = msg.get("cmd")
    if cmd == "stop":
        _log("NX - Bridge: stopping server…")
        return {"ok": True, "stdout": "stopping", "error": ""}, False
    if cmd == "ping":
        _log("NX - Bridge: ping — server alive, waiting for next command.")
        return {"ok": True, "stdout": "pong", "error": ""}, True
    if cmd == "reset":
        global _ns
        _ns = _fresh_namespace()
        _log("NX - Bridge: namespace reset.")
        return {"ok": True, "stdout": "namespace reset", "error": ""}, True
    if cmd == "screenshot":
        ok, out, err = _screenshot(msg.get("path"))
        _log("NX - Bridge: screenshot %s" % ("saved" if ok else "FAILED"))
        return {"ok": ok, "stdout": out, "error": err}, True
    code = msg.get("code")
    if not code:
        return {
            "ok": False,
            "stdout": "",
            "error": "no 'code' or 'cmd' in message",
        }, True
    ok, out, err = _run_snippet(code)
    status = "OK" if ok else "ERROR"
    _log("NX - Bridge: %s — %s" % (_summarize(code), status))
    return {"ok": ok, "stdout": out, "error": err}, True


def _recv_line(conn, buf):
    """Read one newline-delimited message; return (line_bytes, remaining_buf).

    Waits without blocking the UI: while no data is ready we pump NX's message
    queue so the window keeps repainting and responding to the user.
    """
    while True:
        nl = buf.find(b"\n")
        if nl != -1:
            return buf[:nl], buf[nl + 1 :]
        ready, _, _ = select.select([conn], [], [], 0.02)
        if not ready:
            _pump_messages()
            continue
        chunk = conn.recv(65536)
        if not chunk:
            return None, buf
        buf += chunk


def serve():
    srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    srv.bind((HOST, PORT))
    srv.listen(1)
    srv.setblocking(False)
    _log("NX debug server ready on %s:%d — waiting for NX - Bridge." % (HOST, PORT))

    running = True
    try:
        while running:
            # Idle-wait for a connection without freezing NX: pump the UI
            # message queue until a client is ready to accept.
            ready, _, _ = select.select([srv], [], [], 0.05)
            if not ready:
                _pump_messages()
                continue
            conn, _addr = srv.accept()
            conn.setblocking(False)
            buf = b""
            try:
                # Service every message on this connection until the client
                # closes it (the client sends one message per invocation).
                while True:
                    line, buf = _recv_line(conn, buf)
                    if line is None:
                        break
                    s = line.decode("utf-8").strip()
                    if not s:
                        continue
                    try:
                        msg = json.loads(s)
                    except Exception as exc:  # noqa: BLE001
                        reply = {
                            "ok": False,
                            "stdout": "",
                            "error": "bad JSON: %s" % exc,
                        }
                        keep = True
                    else:
                        reply, keep = _handle_message(msg)
                    conn.sendall((json.dumps(reply) + "\n").encode("utf-8"))
                    if not keep:
                        running = False
                        break
            except (ConnectionAbortedError, ConnectionResetError, OSError) as exc:
                _log("Client disconnected: %s — waiting for next connection." % exc)
            finally:
                try:
                    conn.close()
                except Exception:
                    pass
    finally:
        try:
            srv.close()
        except Exception:
            pass
        _log("NX debug server stopped.")


if __name__ == "__main__":
    serve()
