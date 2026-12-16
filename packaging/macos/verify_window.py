"""Check stored Finder metadata and observe a normal Launch Services application launch."""
import hashlib
import os
from pathlib import Path
import plistlib
import re
import shutil
import sqlite3
import subprocess
import sys
import time
from urllib.request import urlopen

from ds_store import DSStore

def run(*args, check=True, timeout=30):
    return subprocess.run(args, check=check, text=True, capture_output=True, timeout=timeout)

def apple(script):
    try:
        return run("osascript", "-e", script, timeout=8).stdout.strip()
    except (subprocess.SubprocessError, OSError):
        return ""

def log(message):
    print(message, flush=True)
    with open(os.environ["GITHUB_STEP_SUMMARY"], "a") as f:
        print("- " + message, file=f)

dmg, original = map(Path, sys.argv[1:])
volume = Path("/Volumes/ChemPipe")
assert not volume.exists()
run("open", str(dmg), check=False)
for _ in range(45):
    if (volume / ".DS_Store").exists():
        break
    time.sleep(1)
if not volume.exists():
    run("hdiutil", "attach", "-readonly", "-nobrowse", "-mountpoint", str(volume), str(dmg))
    log("Mounted via hdiutil fallback.")
app = volume / "ChemPipe.app"
assert (volume / "Applications").is_symlink() and (volume / "Applications").resolve() == Path("/Applications")
with DSStore.open(str(volume / ".DS_Store"), "r") as ds:
    assert tuple(ds["ChemPipe.app"]["Iloc"]) == (150, 138)
    assert tuple(ds["Applications"]["Iloc"]) == (430, 138)
    assert ds["."]["icvp"]["backgroundType"] == 2
    assert ds["."]["icvp"]["backgroundImageAlias"]
assert (volume / ".background.png").read_bytes() == Path("packaging/macos/install-window.png").read_bytes()
icon = app / "Contents/Resources/ChemPipe.icns"
assert icon.read_bytes() == (original / icon.relative_to(app)).read_bytes()
assert plistlib.loads((app / "Contents/Info.plist").read_bytes())["CFBundleIconFile"] == icon.name
run("sips", "-s", "format", "png", str(icon), "--out", os.path.join(os.environ["RUNNER_TEMP"], "verified-icon.png"))
log("Verified icon resource, Applications shortcut, saved icon coordinates and arrow background in the mounted disk image.")
windows = apple('tell application "Finder" to get name of every Finder window')
log("Finder window observed: ChemPipe." if "ChemPipe" in windows else "Finder window observation unavailable.")
dest = Path.home() / "Applications/ChemPipe.app"
assert not dest.exists()
dest.parent.mkdir(exist_ok=True)
run("ditto", str(app), str(dest))
run("codesign", "--verify", "--deep", "--strict", str(dest))

def digest(path):
    h = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            h.update(block)
    return h.digest()

def manifest(folder):
    return {str(p.relative_to(folder)): digest(p)
            for p in folder.rglob("*") if p.is_file()}

assert manifest(original) == manifest(dest)
log("All copied application files match the current build before packaging.")
run("hdiutil", "detach", str(volume))
run("open", str(dest))
endpoint = None
for _ in range(180):
    for pid in run("pgrep", "-f", "Contents/Resources/service.py", check=False).stdout.split():
        text = run("lsof", "-nP", "-a", "-p", pid, "-iTCP", "-sTCP:LISTEN", check=False).stdout
        match = re.search(r"127\.0\.0\.1:(\d+)\s+\(LISTEN\)", text)
        if match:
            endpoint = "http://127.0.0.1:" + match[1] + "/"
            break
    if endpoint:
        break
    time.sleep(1)
assert endpoint, "Launch Services did not start the local backend"
assert "ChemPipe" in urlopen(endpoint, timeout=10).read().decode()
log("Opening ChemPipe.app through Launch Services started the backend and served the ChemPipe interface.")

def browser_visit():
    for path, query in [(Path.home()/"Library/Safari/History.db","SELECT url FROM history_items WHERE url LIKE ?"),
                        (Path.home()/"Library/Application Support/Google/Chrome/Default/History","SELECT url FROM urls WHERE url LIKE ?")]:
        if path.exists():
            try:
                with sqlite3.connect(path.as_uri()+"?mode=ro", uri=True, timeout=1) as con:
                    if con.execute(query, (endpoint+"%",)).fetchone():
                        return path.parent.name
            except sqlite3.Error:
                pass
    for name, command in [("Safari", "URL of current tab of front window"),
                          ("Google Chrome", "URL of active tab of front window")]:
        if run("pgrep", "-x", name, check=False).returncode == 0:
            if apple(f'tell application "{name}" to get {command}').startswith(endpoint):
                return name
    return ""

browser = ""
for _ in range(4):
    browser = browser_visit()
    if browser:
        break
    time.sleep(2)
log("Observed the automatically opened local URL in " + browser + "." if browser else "Browser navigation could not be independently observed.")
