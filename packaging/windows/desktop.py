"""Windowless Windows launcher for the installed local web application."""
import ctypes
from ctypes import wintypes
import os
from pathlib import Path
import sys
import tempfile
import threading
import webbrowser

kernel = ctypes.WinDLL("kernel32", use_last_error=True)
for name, args, result in (
    ("CreateMutexW", [wintypes.LPVOID, wintypes.BOOL, wintypes.LPCWSTR], wintypes.HANDLE),
    ("CreateEventW", [wintypes.LPVOID, wintypes.BOOL, wintypes.BOOL, wintypes.LPCWSTR], wintypes.HANDLE),
    ("WaitForMultipleObjects", [wintypes.DWORD, ctypes.POINTER(wintypes.HANDLE), wintypes.BOOL, wintypes.DWORD], wintypes.DWORD),
    ("SetEvent", [wintypes.HANDLE], wintypes.BOOL),
    ("CloseHandle", [wintypes.HANDLE], wintypes.BOOL),
):
    function = getattr(kernel, name)
    function.argtypes, function.restype = args, result


def checked(handle):
    if not handle:
        raise ctypes.WinError(ctypes.get_last_error())
    return handle


def launch():
    home = Path(os.environ["LOCALAPPDATA"]) / "ChemPipe"
    prefix = "Local\\ChemPipe-Desktop-Session"
    handles = []
    try:
        for suffix in ("-open", "-stop"):
            handles.append(checked(kernel.CreateEventW(None, False, False, prefix + suffix)))
        mutex = checked(kernel.CreateMutexW(None, False, prefix))
        existing = ctypes.get_last_error() == 183
        handles.append(mutex)
        if "--check-running" in sys.argv:
            return int(existing)
        if "--stop" in sys.argv or existing:
            if existing:
                checked(kernel.SetEvent(handles[int("--stop" in sys.argv)]))
            return 0

        from chemworkflow.server import make_server
        home.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(prefix="ChemPipe-") as folder:
            with make_server(Path(folder)) as server:
                url = f"http://127.0.0.1:{server.server_port}/"
                thread = threading.Thread(target=server.serve_forever, daemon=True)
                thread.start()
                endpoint = home / "session.txt"
                try:
                    endpoint.write_text(url, encoding="ascii")
                    if "--no-browser" not in sys.argv:
                        webbrowser.open(url)
                    events = (wintypes.HANDLE * 2)(*handles[:2])
                    while True:
                        event = kernel.WaitForMultipleObjects(2, events, False, 0xffffffff)
                        if event == 1:
                            break
                        if event != 0:
                            raise ctypes.WinError(ctypes.get_last_error())
                        webbrowser.open(url)
                finally:
                    server.shutdown()
                    thread.join()
                    endpoint.unlink(missing_ok=True)
    finally:
        for handle in reversed(handles):
            kernel.CloseHandle(handle)
    return 0


if __name__ == "__main__":
    try:
        sys.exit(launch())
    except Exception as exc:
        ctypes.windll.user32.MessageBoxW(None, f"ChemPipe could not start or finish its local session.\n\n{exc}\n\nCheck that your user-data folder is writable, then reopen ChemPipe.", "ChemPipe", 0x10)
        sys.exit(2)
