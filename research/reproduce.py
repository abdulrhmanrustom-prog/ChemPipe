"""Recreate manuscript displays by default. Full chemical replay is opt-in."""

from pathlib import Path
import argparse
import csv
import gzip
import hashlib
import json
import os
import shutil
import subprocess
import sys
import urllib.request

ROOT = Path(__file__).resolve().parent
DATA = ROOT / "data"
SCRIPTS = ROOT / "scripts"
OUT = ROOT / "generated"
STUDY = OUT / "study"
MANIFEST = json.loads((DATA / "manifest.json").read_bytes())
TABLES = {2: [2], 3: [3, 4], 4: [5], 5: [6]}


def sha(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def check():
    if not __debug__:
        raise RuntimeError("Use Python without -O")
    for line in (ROOT / "SHA256SUMS").read_text().splitlines():
        digest, name = line.split("  ", 1)
        if sha(ROOT / name) != digest:
            raise ValueError(f"Checksum mismatch: {name}")
    print("Verified study files.", flush=True)


def samples():
    target = OUT / "PubChem"
    target.mkdir(parents=True, exist_ok=True)
    with gzip.open(DATA / "PubChem_1000000.csv.gz") as src:
        buf = bytearray(src.readline())
        count = 0
        for row in MANIFEST["PubChem"]["samples"]:
            for _ in range(count, int(row["records"])):
                buf.extend(src.readline())
            count = int(row["records"])
            assert hashlib.sha256(buf).hexdigest() == row["sha256"]
            (target / row["file"]).write_bytes(buf)
            print(row["file"], row["sha256"])
        assert not src.read(1)


def stage():
    """Isolate the study engine from the installed application."""
    validation = STUDY / "Validation"
    for folder in ["Validation", "COCONUT", "LIT_PCBA", "Diversity"]:
        (STUDY / folder).mkdir(parents=True, exist_ok=True)
    for filename in (
        "Recommended.json",
        "freeze.json",
        "Expected_Results.csv",
        "Reference_Dataset.csv",
    ):
        shutil.copyfile(DATA / filename, validation / filename)
    shutil.copytree(
        SCRIPTS / "chemworkflow",
        validation / "chemworkflow",
        dirs_exist_ok=True,
        ignore=shutil.ignore_patterns("__pycache__"),
    )
    lit = MANIFEST["LIT_PCBA"]
    (STUDY / "COCONUT/headers.json").write_text(
        json.dumps(MANIFEST["COCONUT"]["headers"])
    )
    (STUDY / "LIT_PCBA/source.json").write_text(
        json.dumps({k: v for k, v in lit.items() if k != "members"})
    )
    with (STUDY / "LIT_PCBA/source_manifest.csv").open(
        "w", encoding="utf8", newline=""
    ) as f:
        writer = csv.DictWriter(f, fieldnames=list(lit["members"][0]))
        writer.writeheader()
        writer.writerows(lit["members"])


def sources(fetch):
    for folder in ("COCONUT", "LIT_PCBA"):
        source = MANIFEST[folder]
        url = source["archive"]
        dest = STUDY / folder / url.rsplit("/", 1)[-1]
        if fetch and not dest.exists():
            tmp = dest.with_suffix(".part")
            with (
                urllib.request.urlopen(url, timeout=180) as stream,
                tmp.open("wb") as f,
            ):
                shutil.copyfileobj(stream, f)
            assert sha(tmp) == source["sha256"], url
            tmp.replace(dest)
        assert sha(dest) == source["sha256"], dest
        print("Verified", dest)


def run(python, script, *args, folder=None):
    subprocess.run(
        [str(python), "-B", str(SCRIPTS / script), *map(str, args)],
        cwd=STUDY / folder if folder else ROOT,
        check=True,
    )


def verify(numbers):
    from scripts import verify_results as checks

    if 2 in numbers:
        checks.validation(STUDY / "Validation/results")
    if 3 in numbers:
        checks.libraries(STUDY / "COCONUT/results", STUDY / "LIT_PCBA/aggregate")
    if 4 in numbers:
        checks.diversity(STUDY / "Diversity/results")
    print("Verified replay outputs against manuscript results.")


def replay(numbers, python, offline):
    os.environ["OPENBLAS_NUM_THREADS"] = "3"
    stage()
    validation = "02_chemical_validation.py"
    run(python, validation, "check", folder="Validation")
    if 2 in numbers:
        run(python, validation, "run", folder="Validation")
    if 3 in numbers or 4 in numbers:
        sources(not offline)
        library = "03_library_reduction_and_active_retention.py"
        for folder, steps in [
            ("COCONUT", ["prepare_coconut", "process_coconut", "analyze_coconut"]),
            ("LIT_PCBA", ["process_lit_pcba", "analyze_lit_pcba"]),
        ]:
            for step in steps:
                run(python, library, step, folder=folder)
        verify([3])
    if 4 in numbers:
        run(python, "04_structural_diversity.py", folder="Diversity")
    verify([i for i in numbers if i in (2, 4)])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "experiment",
        choices=[
            "2",
            "3",
            "4",
            "5",
            "all",
            "check",
            "stage",
            "fetch",
            "sources",
            "samples",
        ],
        nargs="?",
        default="all",
    )
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument(
        "--replay",
        metavar="CHEM_PYTHON",
        type=Path,
        help="Run chemistry in the separate frozen environment. Experiment 4 includes 3.",
    )
    mode.add_argument(
        "--verify",
        action="store_true",
        help="Check existing replay results without running chemistry.",
    )
    parser.add_argument(
        "--offline",
        action="store_true",
        help="Require pre-positioned archives for chemical replay.",
    )
    args = parser.parse_args()
    key = args.experiment
    if key in ("check", "stage", "fetch", "sources", "samples") and (
        args.replay or args.verify or args.offline
    ):
        parser.error("Select an experiment or all for replay options")
    if args.offline and not args.replay:
        parser.error("--offline requires --replay")
    check()
    if key == "check":
        return
    if key == "samples":
        return samples()
    if key in ("stage", "fetch", "sources"):
        stage()
        if key != "stage":
            sources(key == "fetch")
        return
    numbers = list(TABLES) if key == "all" else [int(key)]
    if args.replay and numbers != [5]:
        replay(numbers, args.replay.absolute(), args.offline)
    if args.verify and numbers != [5]:
        verify(numbers)
    if 5 in numbers:
        run(sys.executable, "05_computational_performance.py")
    run(sys.executable, "render_figures.py", *numbers)
    run(sys.executable, "render_tables.py", *(t for n in numbers for t in TABLES[n]))
    print("Manuscript PDFs:", OUT)


if __name__ == "__main__":
    main()
