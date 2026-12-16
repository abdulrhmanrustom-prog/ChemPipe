from pathlib import Path
import hashlib, sys, json, csv, datetime, contextlib, collections
import numpy as np

root = Path.cwd().parent
engine_root = root / "Validation"
sys.path.insert(0, str(engine_root))
from chemworkflow import engine as eng

csv.field_size_limit(2**31 - 1)
C = collections.Counter
G = collections.defaultdict


def now():
    return datetime.datetime.now(datetime.timezone.utc).isoformat()


def sha(p):
    with Path(p).open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def save(p, d):
    p = Path(p)
    tmp = p.with_suffix(".tmp")
    tmp.write_text(json.dumps(d, indent=2, allow_nan=False), encoding="utf8")
    tmp.replace(p)


def get(p):
    return json.loads(Path(p).read_bytes())


def rows(p):
    with Path(p).open(encoding="utf-8-sig", newline="") as f:
        yield from csv.DictReader(f, strict=True)


def writer(stack, p, fields):
    f = stack.enter_context(Path(p).open("w", encoding="utf8", newline=""))
    w = csv.DictWriter(f, fieldnames=fields, extrasaction="ignore")
    w.writeheader()
    return w.writerow


def write(p, data, fields=None):
    with contextlib.ExitStack() as s:
        add = writer(s, p, fields or list(data[0]))
        for r in data:
            add(r)


def progress(task, inp, out, status="verified", note=""):
    p = root / "Research_Progress.csv"
    with p.open("a", newline="") as f:
        w = csv.writer(f)
        if f.tell() == 0:
            w.writerow(["UTC", "task", "input", "output", "status", "notes"])
        w.writerow([now(), task, inp, out, status, note])


def pct(x, n):
    return 100 * x / n if n else None


def ratio(x, n):
    return x / n if n else None


def quant(v):
    if not len(v):
        return {}
    return dict(
        zip(
            ["min", "p025", "q1", "median", "q3", "p975", "max"],
            np.quantile(v, [0, 0.025, 0.25, 0.5, 0.75, 0.975, 1]).tolist(),
        ),
        mean=float(np.mean(v)),
    )


def verify():
    v = get(engine_root / "freeze.json")
    for k, h in v["modules"].items():
        assert sha(engine_root / k) == h
    assert sha(engine_root / "Recommended.json") == v["preset_sha256"]
    assert eng.workflow_id(eng.recommended()) == v["config_id"]
    assert np.__version__ == "2.2.6"
    return v


def seal(folder):
    files = {
        p.relative_to(folder).as_posix(): sha(p)
        for p in Path(folder).rglob("*")
        if p.is_file() and p.name != "checksums.json"
    }
    save(Path(folder) / "checksums.json", files)


def valid(folder):
    p = Path(folder) / "checksums.json"
    if not p.exists():
        return False
    for n, h in get(p).items():
        assert sha(Path(folder) / n) == h, n
    return True


def decision(r):
    return "retained" if r["CW_status"] == "retained" else r["CW_stage"]


def eligible(r):
    return decision(r) in ("retained", "selection")


def counts(a):
    return dict(C(a))
