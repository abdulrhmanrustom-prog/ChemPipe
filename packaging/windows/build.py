"""Build on Windows x64 with Python 3.12. The output directory must be new."""
import argparse
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import urllib.request
from zipfile import ZipFile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
PYTHON = "python-3.12.10-embed-amd64.zip"
INNO = "innosetup-7.1.1-x64.exe"


def obtain(cache, name, url, digest):
    file = cache / name
    if not file.exists():
        temp = file.with_suffix(".part")
        urllib.request.urlretrieve(url, temp)
        temp.replace(file)
    if hashlib.file_digest(file.open("rb"), "sha256").hexdigest() != digest:
        raise ValueError(f"SHA-256 verification failed for {name}")
    return file


def build(out, cache):
    out.mkdir(parents=True, exist_ok=False)
    cache.mkdir(parents=True, exist_ok=True)
    stage = out / "payload"
    runtime = stage / "runtime"
    library = runtime / "packages"
    with ZipFile(obtain(cache, PYTHON, "https://www.python.org/ftp/python/3.12.10/" + PYTHON,
                        "4acbed6dd1c744b0376e3b1cf57ce906f9dc9e95e68824584c8099a63025a3c3")) as z:
        z.extractall(runtime)
    tool = obtain(cache, INNO, "https://github.com/jrsoftware/issrc/releases/download/is-7_1_1/" + INNO,
                  "8a5a6711c3766a6e5fb74f280ba0e3551e719ce94538d901fdbd1f8f9920b3f0")
    compiler = out / "toolchain"
    subprocess.run([str(tool), "/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART", "/CURRENTUSER",
                    "/PORTABLE=1", "/NOICONS", f"/DIR={compiler}"], check=True)
    for line in (HERE / "wheels.sha256").read_text().splitlines():
        digest, name = line.split()
        url = ""
        if not (cache / name).exists():
            pkg, version = name.split("-")[:2]
            with urllib.request.urlopen(f"https://pypi.org/pypi/{pkg}/{version}/json") as res:
                url = next(item["url"] for item in json.load(res)["urls"] if item["filename"] == name)
        with ZipFile(obtain(cache, name, url, digest)) as z:
            if any(".data/" in path for path in z.namelist()):
                raise ValueError(f"Wheel requires relocation: {name}")
            z.extractall(library)
    (runtime / "python312._pth").write_text("python312.zip\n.\npackages\n..\n", encoding="ascii")
    shutil.copytree(ROOT / "chemworkflow", stage / "chemworkflow", ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
    for file in ("LICENSE", "Recommended.json", "requirements.txt"):
        shutil.copyfile(ROOT / file, stage / file)
    for file in ("ChemPipe.ico", "desktop.py"):
        shutil.copyfile(HERE / file, stage / file)
    shutil.copyfile(ROOT / "packaging/windows/Windows.md", stage / "Windows.txt")
    shutil.copyfile(ROOT / "packaging/Third-party.md", stage / "Third-party.txt")
    shutil.copyfile(compiler / "license.txt", stage / "Inno-Setup-license.txt")
    (stage / "examples").mkdir()
    shutil.copyfile(ROOT / "tests/fixtures/chemical_fixture.csv", stage / "examples/chemical_fixture.csv")
    exe = out / "ChemPipe_Setup.exe"
    subprocess.run([str(compiler / "ISCC.exe"), "/Q", f"/DPayload={stage}",
                    f"/DDestination={out}", str(HERE / "setup.iss")], check=True)
    with exe.open("rb") as stream:
        digest = hashlib.file_digest(stream, "sha256").hexdigest()
    (out / "SHA256SUMS.txt").write_text(f"{digest}  {exe.name}\n", encoding="ascii")
    print(exe, digest)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("output", type=Path)
    parser.add_argument("--cache", type=Path, default=Path.home() / ".cache/chempipe-build")
    args = parser.parse_args()
    build(args.output.resolve(), args.cache.resolve())
