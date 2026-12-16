import csv
import hashlib
import json
import platform
import sqlite3
import tempfile
import time
import uuid
from collections import Counter
from contextlib import closing, ExitStack
from datetime import datetime, timezone
from pathlib import Path
import psutil
from rdkit import Chem
from .config import (
    canonical,
    validate,
    recommended,
    workflow_id,
    STAGES,
    FIELDS,
    LIMITS,
)
from .selection import rank, select
from .formats import records, write_sdf
from .structures import recover_parent, parse, prepare, identities, connectivity, Unsupported
from .profiling import descriptors, failures, catalog, matches, scaffold


class Cancelled(Exception):
    pass


COLUMNS = (
    "record_key source_id standardized_smiles inchikey stereo_status unspecified_count duplicate_group representative_key status stage reason warnings".split()
    + FIELDS
    + list(LIMITS)
    + [r + "_failed" for r in LIMITS]
    + [s + t for s in ("PAINS", "BRENK") for t in ("_matches", "_count")]
    + ["score", "score_max", "scaffold", "acyclic"]
)


def run(
    path,
    destination,
    smiles="smiles",
    identifier="",
    configuration=None,
    chunk=256,
    progress=lambda *args: None,
    cancelled=lambda: False,
    sdf=False,
    input_name=None,
):
    path, destination = Path(path), Path(destination)
    if destination.exists():
        raise FileExistsError("Choose a new output directory")
    if type(chunk) is not int or chunk < 1:
        raise ValueError("Chunk size must be positive")
    config = validate(recommended() if configuration is None else configuration)
    started = time.perf_counter()
    for name, mode in config["alerts"].items():
        if mode != "disabled":
            catalog(name)
    date = datetime.now(timezone.utc).isoformat()
    run_id = str(uuid.uuid4())
    columns = {}
    times = Counter()
    excluded = Counter()
    alerts = Counter(dict(evaluated=0, PAINS=0, BRENK=0, overlap=0, union=0))
    rule_counts = {
        name: Counter(dict(evaluated=0, passed=0, failed=0)) for name in LIMITS
    }
    process = psutil.Process()
    peak = 0

    def notify(stage, i):
        nonlocal peak
        if cancelled():
            raise Cancelled("Run cancelled")
        if i % min(chunk, 64) == 0 or i == 1:
            peak = max(peak, process.memory_info().rss)
            progress(stage, i, time.perf_counter() - started)

    def timed(stage, fn, *args):
        before = time.perf_counter()
        try:
            return fn(*args)
        finally:
            times[stage] += time.perf_counter() - before

    def reject(result, stage, reason):
        result.update(status="excluded", stage=stage, reason=str(reason))
        excluded[stage] += 1

    with path.open("rb") as raw:
        checksum = hashlib.file_digest(raw, "sha256").hexdigest()
    destination.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=destination.parent) as tmp, closing(
        sqlite3.connect(Path(tmp) / "spool.db")
    ) as db:
        db.execute(
            "PRAGMA synchronous=OFF"
        )  # Disposable spool. Only completed exports are published.
        db.execute(
            "CREATE TABLE rows(i INTEGER PRIMARY KEY,source TEXT,id TEXT,identity TEXT,grp TEXT,result TEXT,core TEXT,score INTEGER)"
        )
        total = 0
        for total, row in enumerate(records(path), 1):
            notify("Validation and standardization", total)
            if (
                smiles not in row
                or identifier
                and identifier not in row
                and path.suffix.lower() != ".sdf"
            ):
                raise ValueError("Selected input field is absent")
            columns.update(dict.fromkeys(row))
            sid = row.get(identifier, "")
            result = dict(record_key=total, source_id=sid)
            group = identity = None
            stage = "validation"
            try:
                m = timed(
                    stage,
                    parse,
                    row[smiles],
                    path.suffix.lower() == ".sdf" and smiles == "molblock",
                )
                stage = "standardization"
                m = timed(stage, prepare, m, config)
                result.update(timed(stage, identities, m))
                identity = result["standardized_smiles"]
                group = (
                    connectivity(m)
                    if config["identity"] == "connectivity"
                    else identity
                )
                if config["identity"] != "disabled":
                    result["duplicate_group"] = group
            except (ValueError, RuntimeError, OverflowError) as exc:
                reject(
                    result,
                    stage,
                    ("Unsupported: " if isinstance(exc, Unsupported) else "")
                    + str(exc),
                )
            db.execute(
                "INSERT INTO rows VALUES(?,?,?,?,?,?,NULL,NULL)",
                (total, canonical(row), sid, identity, group, canonical(result)),
            )
            if total % chunk == 0:
                db.commit()
        if not total:
            raise ValueError("Database contains no records")
        if config["identity"] != "disabled":
            tick = time.perf_counter()
            previous = None
            for n, (i, g, r) in enumerate(
                db.execute(
                    "SELECT i,grp,result FROM rows WHERE grp IS NOT NULL ORDER BY grp,id,source,i"
                ),
                1,
            ):
                notify("Duplicate removal", n)
                result = json.loads(r)
                if g != previous:
                    previous, rep = g, i
                else:
                    reject(result, "duplicates", "Duplicate standardized identity")
                result["representative_key"] = rep
                db.execute("UPDATE rows SET result=? WHERE i=?", (canonical(result), i))
            times["duplicates"] = time.perf_counter() - tick
        recovered_sdf = {}
        for i, identity, stored in db.execute(
            "SELECT i,identity,result FROM rows ORDER BY i"
        ):
            notify("Descriptors, rules and scaffolds", i)
            r = json.loads(stored)
            if r.get("status") == "excluded":
                continue
            stage = "descriptors"
            try:
                try:
                    m = Chem.MolFromSmiles(identity)
                except (ValueError, RuntimeError, OverflowError, TypeError):
                    m = None
                if m is None:
                    source = db.execute("SELECT source FROM rows WHERE i=?", (i,)).fetchone()[0]
                    value = json.loads(source)[smiles]
                    try:
                        block = path.suffix.lower() == ".sdf" and smiles == "molblock"
                        parent = prepare(parse(value, block), config)
                        m = recover_parent(parent, identity)
                    except (ValueError, RuntimeError, OverflowError, TypeError) as exc:
                        raise Unsupported("Standardized identity reparse failed; "
                                          "Kekule recovery failed: " + str(exc)) from exc
                    if sdf:
                        recovered_sdf[i] = Chem.Mol(m)
                    r["warnings"] = "; ".join(filter(None, (
                        r.get("warnings"), "Identity-checked Kekule recovery")))
                r.update(timed(stage, descriptors, m))
                bad = failures(r, config["descriptor_limits"])
                if bad:
                    reject(r, stage, "Descriptor limits: " + ", ".join(bad))
                for stage in ["Lipinski", "Veber", "alerts", "Ghose", "Egan", "Muegge"]:
                    if "status" in r:
                        break
                    if stage == "alerts":
                        hit = []
                        active = [
                            k for k, v in config["alerts"].items() if v != "disabled"
                        ]
                        for name in active:
                            labels = timed(stage, matches, m, name)
                            r[name + "_matches"] = canonical(labels)
                            r[name + "_count"] = len(labels)
                            if labels:
                                hit.append(name)
                        alerts["evaluated"] += bool(active)
                        alerts.update(hit)
                        alerts["overlap"] += len(hit) == 2
                        alerts["union"] += bool(hit)
                        mandatory = [k for k in hit if config["alerts"][k] == "exclude"]
                        if mandatory:
                            reject(r, stage, ", ".join(mandatory))
                    else:
                        rule = config["rules"][stage]
                        if rule["mode"] == "disabled":
                            continue
                        bad = timed(stage, failures, r, rule["limits"])
                        passed = len(bad) <= rule["violations"]
                        rule_counts[stage]["evaluated"] += 1
                        rule_counts[stage]["passed" if passed else "failed"] += 1
                        r[stage] = "pass" if passed else "fail"
                        r[stage + "_failed"] = canonical(bad)
                        if not passed and rule["mode"] == "exclude":
                            reject(r, stage, ", ".join(bad))
                if "status" not in r:
                    stage = "ranking"
                    tick = time.perf_counter()
                    r["score"], r["score_max"] = rank(r, config["rules"])
                    times[stage] += time.perf_counter() - tick
                    stage = "scaffolds"
                    if config["scaffold"] != "disabled":
                        core = timed(stage, scaffold, m, config["scaffold"])
                        r.update(scaffold=core, acyclic=not core)
            except (ValueError, RuntimeError, OverflowError) as exc:
                reject(r, stage, "Calculation failed: " + str(exc))
            db.execute(
                "UPDATE rows SET result=?,core=?,score=? WHERE i=?",
                (canonical(r), r.get("scaffold"), r.get("score"), i),
            )
        tick = time.perf_counter()
        acyclic, before, after = select(db, config["cap"], notify, reject)
        times["selection"] = time.perf_counter() - tick
        mapping = {}
        occupied = set(columns)
        for field in COLUMNS:
            name = "CW_" + field
            while name in occupied:
                name = "CW_" + name
            occupied.add(name)
            mapping[field] = name
        out = Path(tmp) / "complete"
        sdf_tag = "CW_record_json"
        while sdf_tag in occupied:
            sdf_tag = "CW_" + sdf_tag
        out.mkdir()
        tick = time.perf_counter()
        retained = 0
        with ExitStack() as stack:
            writers = []
            header = list(columns) + list(mapping.values())
            for file in ("Processing_Report.csv", "Cleaned_Database.csv"):
                stream = stack.enter_context(
                    (out / file).open("w", encoding="utf-8", newline="")
                )
                writer = csv.DictWriter(stream, fieldnames=header)
                writer.writeheader()
                writers.append(writer)
            sd = (
                stack.enter_context(Chem.SDWriter(str(out / "Cleaned_Database.sdf")))
                if sdf
                else None
            )
            for i, src, res in db.execute(
                "SELECT i,source,result FROM rows ORDER BY i"
            ):
                notify("Export", i)
                r = json.loads(res)
                keep = "status" not in r
                if keep:
                    retained += 1
                    r.update(status="retained", stage="export", reason="")
                row = json.loads(src)
                row.update(
                    {name: r.get(k, "not evaluated") for k, name in mapping.items()}
                )
                writers[0].writerow(row)
                if keep:
                    writers[1].writerow(row)
                    if sd is not None:
                        write_sdf(sd, r, row, sdf_tag, recovered_sdf.pop(i, None))
        times["export"] = time.perf_counter() - tick
        counts = {}
        remaining = total
        for stage in STAGES:
            counts[stage] = dict(
                entering=remaining,
                excluded=excluded[stage],
                remaining=remaining - excluded[stage],
                seconds=times[stage],
            )
            remaining -= excluded[stage]
        if remaining != retained:
            raise RuntimeError("Record accounting failed")
        peak = max(peak, process.memory_info().rss)
        elapsed = time.perf_counter() - started
        manifest = dict(
            configuration=config,
            workflow_id=workflow_id(config),
            run=dict(
                run_id=run_id,
                started_utc=date,
                status="complete",
                input_sha256=checksum,
                filename=input_name or path.name,
                smiles_field=smiles,
                id_field=identifier,
                workers=1,
                chunk=chunk,
                records=total,
                retained=retained,
                seconds=elapsed,
                records_per_second=total / elapsed,
                python=platform.python_version(),
                system=platform.platform(),
                sampled_process_peak_rss_bytes=peak,
                stages=counts,
                alert_summary=dict(alerts),
                rule_counts=rule_counts,
                modified_rule_thresholds=[
                    k
                    for k, v in config["rules"].items()
                    if v["limits"] != LIMITS[k] or v["violations"] != 0
                ],
                acyclic=acyclic,
                scaffold_frequency_before=before,
                scaffold_frequency_after=dict(after),
                fields=mapping,
                sdf_record_json_tag=sdf_tag if sdf else None,
            ),
        )
        (out / "Workflow.json").write_text(
            json.dumps(manifest, indent=2, ensure_ascii=False), encoding="utf-8"
        )
        if cancelled():
            raise Cancelled("Run cancelled")
        out.rename(destination)
        return manifest
