"""Separate subprocesses isolate input preparation, chemical processing and analysis."""

from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import contextlib
import csv
import hashlib
import numpy as np
import psutil
import shutil
from common import (
    C,
    decision,
    eligible,
    eng,
    get,
    now,
    pct,
    progress,
    quant,
    ratio,
    root,
    rows,
    save,
    seal,
    sha,
    valid,
    verify,
    write,
    writer,
)


def prepare_coconut():
    import csv, io, hashlib, json, zipfile, psutil, shutil
    from pathlib import Path

    csv.field_size_limit(2**31 - 1)

    def digest(p):
        with Path(p).open("rb") as f:
            return hashlib.file_digest(f, "sha256").hexdigest()

    p = Path("coconut_csv-12-2026.zip")
    h = json.loads(Path("headers.json").read_text(encoding="utf-8-sig"))
    assert int(h["Content-Length"][0]) == p.stat().st_size
    sha = digest(p)
    assert sha == "157a3872a122efca14d948b84b48bd9fb854c6e248de0dcf0a32fc68d85069d3"
    with p.open("rb") as f:
        parts = [
            hashlib.md5(block).digest() for block in iter(lambda: f.read(8388608), b"")
        ]
    etag = hashlib.md5(b"".join(parts)).hexdigest() + "-" + str(len(parts))
    print(etag, h["ETag"], flush=True)
    ids = set()
    missing = empty = 0
    with zipfile.ZipFile(p) as z:
        assert z.testzip() is None and len(z.namelist()) == 1
        member = z.infolist()[0]
        assert member.date_time[:3] == (2026, 12, 1)
        with z.open(member) as f:
            unpacked = hashlib.file_digest(f, "sha256").hexdigest()
        with (
            io.TextIOWrapper(z.open(member), encoding="utf-8-sig", newline="") as st,
            open("library.stage", "w", newline="", encoding="utf8") as out,
        ):
            r = csv.reader(st, strict=True)
            head = next(r)
            assert head[:2] == ["identifier", "canonical_smiles"]
            w = csv.writer(out)
            w.writerow(["identifier", "smiles", "source_row"])
            for i, row in enumerate(r, 1):
                assert len(row) == len(head), (i, len(row), len(head))
                code, s = row[:2]
                ids.add(code)
                missing += not code.strip()
                empty += not s.strip()
                w.writerow([code, s, i])
    counts = dict(
        rows=i,
        unique_ids=len(ids),
        missing_ids=missing,
        missing_smiles=empty,
        sha256=digest("library.stage"),
    )
    print(counts)
    Path("counts.json").write_text(json.dumps(counts, indent=2))
    info = dict(
        release="December 2026",
        last_modified=h["Last-Modified"][0],
        download_date=h["Date"][0],
        source="https://coconut.naturalproducts.net/download",
        url="https://coconut.s3.uni-jena.de/prod/downloads/2026-12/" + p.name,
        article_doi="10.1093/nar/gkae1063",
        verified_release_doi=None,
        license="CC0",
        bytes=p.stat().st_size,
        sha256=sha,
        member=member.filename,
        csv_sha256=unpacked,
        zip_crc=hex(member.CRC),
        etag_verified=etag == h["ETag"][0].strip('"'),
        columns=head,
        available_memory=psutil.virtual_memory().available,
        disk=shutil.disk_usage(".").free,
        cpu=psutil.cpu_count(),
    )
    Path("acquisition.json").write_text(json.dumps(info, indent=2))
    assert len(ids) == i and missing == 0 and not empty
    Path("library.stage").replace("library.csv")


def process_coconut():
    from pathlib import Path
    import sys, csv, json, hashlib, datetime, psutil, shutil

    root = Path.cwd().parent / "Validation"
    sys.path.insert(0, str(root))
    from chemworkflow import engine as eng

    def digest(p):
        with p.open("rb") as f:
            return hashlib.file_digest(f, "sha256").hexdigest()

    def now():
        return datetime.datetime.now(datetime.timezone.utc).isoformat()

    freeze = json.loads((root / "freeze.json").read_text())
    for k, v in freeze["modules"].items():
        assert digest(root / k) == v
    assert digest(root / "Recommended.json") == freeze["preset_sha256"]
    assert eng.workflow_id(eng.recommended()) == freeze["config_id"]
    p = Path("library.csv")
    counts = json.loads(Path("counts.json").read_text())
    assert digest(p) == counts["sha256"]
    assert (
        counts["rows"] == counts["unique_ids"] == 738793
        and not counts["missing_smiles"]
        and not counts["missing_ids"]
    )
    info = json.loads(Path("acquisition.json").read_text())
    assert info["etag_verified"] and info["sha256"] == digest(
        Path("coconut_csv-12-2026.zip")
    )
    assert (
        counts["sha256"]
        == "788261ff514c963a1662b38c680b7ebb3f549706632a28478d72490d815057cb"
    )
    assert (
        shutil.disk_usage(".").free > 20_000_000_000
        and psutil.virtual_memory().available > 1_000_000_000
    )

    def monitor(stage, i, elapsed):
        if i == 1 or i % 1024 == 0 or i in (64, 256, 512):
            with open("progress.csv", "a", newline="") as f:
                csv.writer(f).writerow(
                    [
                        now(),
                        stage,
                        i,
                        elapsed,
                        psutil.Process().memory_info().rss,
                        shutil.disk_usage(".").free,
                    ]
                )

    if not Path("output").exists():
        monitor("starting", 0, 0)
        eng.run(p, "output", identifier="identifier", progress=monitor)
    w = json.loads(Path("output/Workflow.json").read_text())
    assert (
        w["workflow_id"] == freeze["config_id"]
        and w["run"]["input_sha256"] == counts["sha256"]
        and w["run"]["records"] == counts["rows"]
    )
    Path("export_hashes.json").write_text(
        json.dumps({q.name: digest(q) for q in Path("output").glob("*")}, indent=2)
    )
    monitor("export verified", w["run"]["retained"], w["run"]["seconds"])


def analyze_coconut():
    from pathlib import Path

    v = verify()
    out = Path("output")
    for k, h in get("export_hashes.json").items():
        assert sha(out / k) == h
    wf = get(out / "Workflow.json")
    assert wf["workflow_id"] == v["config_id"]
    N = get("counts.json")["rows"]
    assert wf["run"]["input_sha256"] == sha("library.csv")
    folder = Path("results")
    folder.mkdir(exist_ok=True)

    def f(s):
        return folder / ("E3A_" + s + ".csv")

    def safe(k):
        return k != "not evaluated"

    progress("3A analysis", "output", folder, "running")
    stages = C()
    cores = C()
    final = C()
    ac = C()
    rep = C()
    alerts = C()
    ref = out / "Processing_Report.csv"
    header = list(next(rows(ref)))
    clean = iter(rows(out / "Cleaned_Database.csv"))
    with contextlib.ExitStack() as stack:
        pool = writer(stack, f("Pre_Scaffold_Eligible_Pool"), header)
        for i, (x, r) in enumerate(zip(rows("library.csv"), rows(ref), strict=True), 1):
            assert (
                r["CW_source_id"] == x["identifier"]
                and r["smiles"] == x["smiles"]
                and int(r["source_row"]) == i == int(r["CW_record_key"])
            )
            d = decision(r)
            stages[d] += 1
            if d == "retained":
                assert next(clean) == r
            if safe(r["CW_standardized_smiles"]) and d != "duplicates":
                rep["standardized identities"] += 1
            if safe(r["CW_PAINS_count"]):
                a, b = [int(r["CW_" + k + "_count"]) > 0 for k in ("PAINS", "BRENK")]
                alerts["evaluated"] += 1
                alerts["PAINS only"] += a and not b
                alerts["BRENK only"] += b and not a
                alerts["both"] += a and b
                alerts["neither"] += not (a or b)
                alerts["union"] += a or b
            if eligible(r):
                assert r["CW_Lipinski"] == r["CW_Veber"] == "pass"
                pool(r)
                core = r["CW_scaffold"]
                assert safe(core)
                if core:
                    cores[core] += 1
                else:
                    ac["eligible"] += 1
                if d == "retained":
                    if core:
                        final[core] += 1
                    else:
                        ac["retained"] += 1
    assert next(clean, None) is None and i == N
    assert ac["eligible"] == ac["retained"] and all(
        final[k] == min(n, 3) for k, n in cores.items()
    )
    assert (
        sum(cores.values()) + ac["eligible"] == stages["retained"] + stages["selection"]
    )
    assert wf["run"]["alert_summary"]["union"] == alerts["union"]
    a = []
    left = N
    for k, info in wf["run"]["stages"].items():
        assert info["entering"] == left and info["excluded"] == stages[k]
        left -= stages[k]
        a.append(
            dict(
                stage=k,
                entering=info["entering"],
                excluded=stages[k],
                remaining=left,
                excluded_pct_entering=pct(stages[k], info["entering"]),
                retained_pct_initial=pct(left, N),
            )
        )
    assert left == stages["retained"]
    write(f("Stage_Attrition"), a)
    write(f("Alert_Summary"), [dict(category=k, count=n) for k, n in alerts.items()])
    write(
        f("Dataset_Summary"),
        [
            dict(
                input_records=N,
                **rep,
                eligible=stages["selection"] + left,
                retained=left,
                record_reduction_pct=pct(N - left, N),
                nonempty_scaffolds=len(cores),
            )
        ],
    )
    seal(folder)


def process_lit_pcba():
    import sys, tarfile, subprocess, concurrent.futures
    from pathlib import Path

    v = verify()
    src = get("source.json")
    full = Path("full_data.tgz")
    manifest = list(rows("source_manifest.csv"))
    targets = sorted({r["target"] for r in manifest})
    assert len(targets) == 15 and sum(int(r["rows"]) for r in manifest) == 2808770

    def prepare():
        assert valid(root / "COCONUT/results")
        assert sha(full) == src["sha256"]
        assert (
            shutil.disk_usage(".").free > 40 * 10**9
            and psutil.virtual_memory().available > 1800 * 10**6
        )
        save(
            "resources.json",
            dict(
                utc=now(),
                cpu=psutil.cpu_count(),
                ram=psutil.virtual_memory().available,
                disk=shutil.disk_usage(".").free,
            ),
        )
        with tarfile.open(full) as z:
            for t in targets:
                d = Path(t) / "input"
                if valid(d):
                    continue
                d.mkdir(exist_ok=True, parents=True)
                combined = []
                seen = C()
                for r in manifest:
                    if r["target"] != t:
                        continue
                    block = z.extractfile(r["member"]).read()
                    assert hashlib.sha256(block).hexdigest() == r["sha256"]
                    for line, raw in enumerate(block.decode("utf8").splitlines(), 1):
                        smiles, cid = raw.split()
                        opaque = hashlib.sha256(
                            (t + "|" + cid + "|" + smiles).encode()
                        ).hexdigest()[:24]
                        seen[opaque] += 1
                        combined.append(
                            (
                                opaque + "-" + str(seen[opaque]),
                                smiles,
                                cid,
                                r["group"][:-1],
                                line,
                            )
                        )
                combined.sort()
                assert len(combined) == sum(
                    int(r["rows"]) for r in manifest if r["target"] == t
                )
                with (
                    open(d / "library.csv", "w", newline="") as a,
                    open(d / "mapping.csv", "w", newline="") as b,
                ):
                    x, y = csv.writer(a), csv.writer(b)
                    x.writerow(["record_id", "smiles"])
                    y.writerow(
                        [
                            "target",
                            "record_id",
                            "compound_id",
                            "original_label",
                            "source_line",
                            "original_smiles",
                        ]
                    )
                    for k, s, cid, label, line in combined:
                        x.writerow([k, s])
                        y.writerow([t, k, cid, label, line, s])
                seal(d)
                progress("3B blind input", full, d, note=len(combined))
                del seen, combined

    def run(t):
        d = Path(t)
        assert t in targets and valid(d / "input")
        f = d / "input/library.csv"
        out = d / "output"

        def cb(stage, i, elapsed):
            if i == 1 or i % 4096 == 0:
                with open(d / "progress.csv", "a", newline="") as h:
                    csv.writer(h).writerow(
                        [
                            now(),
                            stage,
                            i,
                            elapsed,
                            psutil.Process().memory_info().rss,
                            shutil.disk_usage(".").free,
                        ]
                    )

        if not out.exists():
            progress("3B processing", f, out, "running")
            eng.run(f, out, identifier="record_id", progress=cb)
        wf = get(out / "Workflow.json")
        assert wf["workflow_id"] == v["config_id"] and wf["run"]["input_sha256"] == sha(
            f
        )
        assert wf["run"]["records"] == sum(
            int(x["rows"]) for x in manifest if x["target"] == t
        )
        if not valid(out):
            seal(out)
        progress("3B export", f, out)

    def child(t):
        with open(Path(t) / "engine.log", "a") as log:
            subprocess.run(
                [sys.executable, "-B", __file__, "process_lit_pcba", t],
                stdout=log,
                stderr=subprocess.STDOUT,
                check=True,
            )

    if len(sys.argv) > 2:
        run(sys.argv[2])
    else:
        prepare()
        order = sorted(
            targets,
            key=lambda t: -sum(int(x["rows"]) for x in manifest if x["target"] == t),
        )
        with concurrent.futures.ThreadPoolExecutor(
            max_workers=min(4, max(1, psutil.cpu_count() // 2))
        ) as pool:
            list(pool.map(child, order))
        progress("3B processing all", full, "15 target outputs")


def analyze_lit_pcba():
    from pathlib import Path

    v = verify()
    manifest = list(rows("source_manifest.csv"))
    targets = sorted(set(x["target"] for x in manifest))

    def file(folder, name):
        return folder / ("E3B_" + name + ".csv")

    def analysis(t, ti):
        d = Path(t)
        out = d / "analysis"
        if valid(out):
            return
        assert valid(d / "output") and valid(d / "input")
        out.mkdir(exist_ok=True)
        f = d / "output/Processing_Report.csv"
        m = d / "input/mapping.csv"
        wf = get(d / "output/Workflow.json")
        assert wf["workflow_id"] == v["config_id"]

        def pairs():
            for r, x in zip(rows(f), rows(m), strict=True):
                assert (
                    r["record_id"] == x["record_id"] == r["CW_source_id"]
                    and x["original_smiles"] == r["smiles"]
                )
                yield r, x

        # Values encode source labels 1 active, 2 inactive, 3 conflict.
        flags = {}
        terminal = {}
        early = C()
        rawcounts = C()
        excluded = C()
        clean = iter(rows(d / "output/Cleaned_Database.csv"))
        for r, x in pairs():
            key = r["CW_standardized_smiles"]
            y = x["original_label"]
            assert y in ("active", "inactive")
            code = 1 if y == "active" else 2
            rawcounts[y] += 1
            stage = decision(r)
            if stage == "retained":
                assert next(clean) == r
            if key == "not evaluated":
                early[y, stage] += 1
                continue
            flags[key] = flags.get(key, 0) | code
            if stage != "duplicates":
                assert key not in terminal
                terminal[key] = stage
        assert next(clean, None) is None and terminal.keys() == flags.keys()
        assert sum(rawcounts.values()) == wf["run"]["records"]
        keys = sorted(flags)
        scoped = [k for k in keys if flags[k] != 3]
        pool = [k for k in scoped if terminal[k] in ("selection", "retained")]
        K = sum(terminal[k] == "retained" for k in pool)
        n = len(scoped)
        inc = C((flags[k], terminal[k]) for k in scoped)
        na = sum(flags[k] == 1 for k in scoped)
        nk = inc[1, "retained"]
        init = ratio(na, n)
        final = ratio(nk, K)
        summary = dict(
            target=t,
            library_retention=ratio(K, n),
            active_retention=ratio(nk, na),
            enrichment=ratio(final, init),
        )
        for which, source, offset in [("A", scoped, 0), ("B", pool, 200)]:
            active = np.array([flags[k] == 1 for k in source], dtype=bool)
            a = int(active.sum())
            runs = []
            for j in range(1, 101):
                seed = 300000 + 1000 * ti + offset + j
                idx = np.random.Generator(np.random.PCG64(seed)).choice(
                    len(source), K, replace=False
                )
                runs.append(ratio(int(active[idx].sum()), a))
            qs = quant(runs)
            for k in ("mean", "p025", "p975"):
                summary[which + "_" + k] = qs[k]
            summary[which + "_observed"] = ratio(nk, a)
            summary[which + "_difference"] = ratio(nk, a) - qs["mean"]
        write(file(out, "Target_Level_Results"), [summary])
        seal(out)

    for i, t in enumerate(targets, 1):
        analysis(t, i)
    a = Path("aggregate")
    a.mkdir(exist_ok=True)
    data = [
        r
        for t in targets
        for r in rows(file(Path(t) / "analysis", "Target_Level_Results"))
    ]
    assert len(data) == 15
    write(file(a, "Target_Level_Results"), data)
    seal(a)


if __name__ == "__main__":
    operations = (
        prepare_coconut,
        process_coconut,
        analyze_coconut,
        process_lit_pcba,
        analyze_lit_pcba,
    )
    {fn.__name__: fn for fn in operations}[sys.argv[1]]()
