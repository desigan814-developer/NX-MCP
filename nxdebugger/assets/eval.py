"""
nx-eval - drive the NX live-debug server from the terminal / VS Code.

The NX side must be running the debug server first:
    Python REPL : run nx_repl/server.py in NX (Journal Player)   (port 5601)
    C# REPL     : run the C# debug listener in NX                 (port 5602)

Usage:
    nx-eval --file snippet.py          # send a file's contents
    nx-eval --code "print(1+1)"        # send an inline snippet
    echo print(1) | nx-eval            # send stdin
    nx-eval --ping                      # health check
    nx-eval --reset                     # clear the REPL namespace
    nx-eval --screenshot                # capture NX window -> temp png
    nx-eval --screenshot view.png       # capture to a specific file
    nx-eval --stop                      # shut the server down
    nx-eval --port 5602 --file snip.cs  # target the C# server

(When not installed as a command, call it as:
    py -3.13 -m nx_repl.eval --file snippet.py
 or by path:
    py -3.13 src/nx_repl/eval.py --file snippet.py)

Exit code is 0 when the snippet ran without error, 1 otherwise, 2 on a
connection/protocol problem. The server's stdout is printed to stdout and any
traceback/error to stderr, so this composes cleanly in an automated loop.
"""

import argparse
import json
import os
import socket
import sys
import tempfile

HOST = "127.0.0.1"
DEFAULT_PORT = int(os.environ.get("NX_REPL_PORT", "5601"))
TIMEOUT = 120.0  # NXOpen operations (part load etc.) can be slow.


def _send(port, message):
    """Open a fresh connection, send one JSON message, return the JSON reply."""
    with socket.create_connection((HOST, port), timeout=10.0) as sock:
        sock.settimeout(TIMEOUT)
        sock.sendall((json.dumps(message) + "\n").encode("utf-8"))
        buf = b""
        while b"\n" not in buf:
            chunk = sock.recv(65536)
            if not chunk:
                break
            buf += chunk
    line = buf.split(b"\n", 1)[0].decode("utf-8").strip()
    if not line:
        raise RuntimeError("empty reply from NX debug server")
    return json.loads(line)


def _build_message(args):
    if args.stop:
        return {"cmd": "stop"}
    if args.ping:
        return {"cmd": "ping"}
    if args.reset:
        return {"cmd": "reset"}
    if args.screenshot is not None:
        path = args.screenshot or os.path.join(
            tempfile.gettempdir(), "nx_screenshot.png"
        )
        return {"cmd": "screenshot", "path": os.path.abspath(path)}
    if args.code is not None:
        code = args.code
    elif args.file:
        with open(args.file, "r", encoding="utf-8") as fh:
            code = fh.read()
    else:
        code = sys.stdin.read()
    if not code.strip():
        raise SystemExit("no code provided (use --file/--code/stdin)")
    return {"code": code}


def main(argv=None):
    parser = argparse.ArgumentParser(description="Drive the NX live-debug server.")
    parser.add_argument(
        "--port",
        type=int,
        default=DEFAULT_PORT,
        help="server port (5601=Python, 5602=C#)",
    )
    parser.add_argument("--file", help="path to a code file to send")
    parser.add_argument("--code", help="inline code string to send")
    parser.add_argument("--ping", action="store_true", help="health check")
    parser.add_argument("--reset", action="store_true", help="clear REPL namespace")
    parser.add_argument("--stop", action="store_true", help="stop the server")
    parser.add_argument(
        "--screenshot",
        nargs="?",
        const="",
        metavar="PATH",
        help="capture the NX graphics window to an image file "
        "(default: temp dir nx_screenshot.png)",
    )
    args = parser.parse_args(argv)

    try:
        message = _build_message(args)
    except SystemExit:
        raise
    except Exception as exc:  # noqa: BLE001
        print("input error: %s" % exc, file=sys.stderr)
        return 2

    try:
        reply = _send(args.port, message)
    except ConnectionRefusedError:
        print(
            "Could not connect to NX debug server on %s:%d.\n"
            "Start it in NX first (Journal Player -> nx_repl/server.py for "
            "Python, or the C# listener for port 5602)." % (HOST, args.port),
            file=sys.stderr,
        )
        return 2
    except Exception as exc:  # noqa: BLE001
        print("connection/protocol error: %s" % exc, file=sys.stderr)
        return 2

    out = reply.get("stdout", "")
    if out:
        sys.stdout.write(out if out.endswith("\n") else out + "\n")
    err = reply.get("error", "")
    if err:
        sys.stderr.write(err if err.endswith("\n") else err + "\n")
    return 0 if reply.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main())
