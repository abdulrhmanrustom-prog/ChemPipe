from pathlib import Path
import sys, hashlib, json, csv, datetime, importlib.metadata as md

assert __debug__
sys.path.insert(0, str(Path.cwd()))
E = Path(".")


def now():
    return datetime.datetime.now(datetime.timezone.utc).isoformat()


def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def read(p):
    with p.open(encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def write(p, rows, fields=None):
    with p.open("w", encoding="utf8", newline="") as f:
        w = csv.DictWriter(
            f, fieldnames=fields or list(dict.fromkeys(k for r in rows for k in r))
        )
        w.writeheader()
        w.writerows(rows)


def log(task, status, inputs, outputs, start, detail):
    p = Path("Research_Progress.csv")
    with p.open("a", newline="", encoding="utf8") as f:
        w = csv.writer(f)
        if not f.tell():
            w.writerow(
                "experiment task status input output start_utc end_utc validation_errors_pending".split()
            )
        w.writerow([2, task, status, inputs, outputs, start, now(), detail])


def verify():
    v = json.loads(Path("freeze.json").read_bytes())
    for k, h in v["modules"].items():
        assert sha(Path(k)) == h, k
    for k, t in v["versions"].items():
        assert md.version(k) == t, k
    from chemworkflow import engine as eng

    assert Path(eng.__file__).resolve().parent == Path.cwd() / "chemworkflow"
    assert sha(Path("Recommended.json")) == v["preset_sha256"]
    assert eng.recommended() == json.loads(Path("Recommended.json").read_bytes())
    assert eng.workflow_id(eng.recommended()) == v["config_id"]
    return v


def run_validation():
    v = verify()
    from chemworkflow import engine as eng
    import numpy as np

    cfg = eng.recommended()
    ref = E
    out = E
    d = read(ref / "Reference_Dataset.csv")
    raw = Path("raw")
    raw.mkdir(exist_ok=True)

    def execute(label, rows, c):
        p = raw / label
        p.mkdir(exist_ok=True)
        f = p / "input.csv"
        dest = p / "out"
        if not f.exists():
            write(f, rows)
        assert read(f) == rows
        if not dest.exists():
            eng.run(f, dest, identifier="record_id", configuration=c)
        w = json.loads((dest / "Workflow.json").read_text())
        assert w["configuration"] == c and eng.workflow_id(
            eng.validate(w["configuration"])
        ) == w["workflow_id"] == eng.workflow_id(c)
        assert w["run"]["input_sha256"] == sha(f)
        obs = read(dest / "Processing_Report.csv")
        assert [x["record_id"] for x in obs] == [x["record_id"] for x in rows]
        assert [x for x in obs if x["CW_status"] == "retained"] == read(
            dest / "Cleaned_Database.csv"
        )
        h = {q.name: sha(q) for q in [f, *dest.glob("*")]}
        check = p / "hashes.json"
        if check.exists():
            assert json.loads(check.read_text()) == h
        else:
            check.write_text(json.dumps(h))
        return w["configuration"]

    start = now()
    for i in range(1, 151):
        case = f"E2-{i:03}"
        start = now()
        group = [x for x in d if x["case_id"] == case]
        c = execute(case, group, cfg)
        execute(case + "-r1", group, c)
        execute(case + "-r2", group, c)
        for j in range(1, 11):
            seed = 200000 + 100 * i + j
            execute(
                case + "-" + str(seed),
                [
                    group[n]
                    for n in np.random.Generator(np.random.PCG64(seed)).permutation(
                        len(group)
                    )
                ],
                c,
            )
        if i % 10 == 0:
            print(i, now(), flush=True)


def analyze_validation():
    v = verify()
    from chemworkflow import engine as eng
    from chemworkflow.profiling import failures
    from rdkit import Chem

    start = now()
    cfg = eng.recommended()
    out = E
    ref = E
    raw = Path("raw")
    res = Path("results")
    res.mkdir(exist_ok=True)

    def save(name, rows):
        write(res / ("E2_" + name + ".csv"), rows)

    def load(label):
        p = raw / label
        h = json.loads((p / "hashes.json").read_text())
        for n, t in h.items():
            assert sha((p if n == "input.csv" else p / "out") / n) == t
        w = json.loads((p / "out/Workflow.json").read_text())
        assert w["workflow_id"] == v["config_id"]
        rows = read(p / "out/Processing_Report.csv")
        mapping = {x["CW_record_key"]: x["record_id"] for x in rows}
        result = {}
        for x in rows:
            r = {
                k[3:]: a
                for k, a in x.items()
                if k.startswith("CW_")
                and k not in ["CW_record_key", "CW_representative_key"]
            }
            r["representative"] = mapping.get(x["CW_representative_key"], "")
            r["decision"] = "retain" if r["status"] == "retained" else r["stage"]
            r["smiles"] = x["smiles"]
            result[x["record_id"]] = r
        for core in {r["scaffold"] for r in result.values()} - {"", "not evaluated"}:
            group = sorted(
                [r for r in result.values() if r["scaffold"] == core],
                key=lambda r: (
                    -int(r["score"]),
                    r["standardized_smiles"],
                    r["source_id"],
                ),
            )
            for i, r in enumerate(group, 1):
                r["derived_rank"] = str(i)
        return result

    def retained(g):
        return {
            r["standardized_smiles"] for r in g.values() if r["decision"] == "retain"
        }

    def compare(a, b, label):
        x, y = retained(a), retained(b)
        return dict(
            run=label,
            identical=a == b,
            same_set=x == y,
            union=len(x | y),
            intersection=len(x & y),
            Jaccard=len(x & y) / len(x | y) if x | y else "undefined",
        )

    gold = read(out / "Expected_Results.csv")
    checks = []
    repro = []
    N = "not evaluated"
    for i in range(1, 151):
        case = f"E2-{i:03}"
        batch = load(case)
        for tag in ["r1", "r2"] + [str(200000 + 100 * i + j) for j in range(1, 11)]:
            name = case + "-" + tag
            repro.append(dict(case_id=case, **compare(batch, load(name), name)))
        for x in [t for t in gold if t["case_id"] == case]:
            key = x["record_id"]
            r = batch[key]

            def test(field, a, b, ok=None):
                checks.append(
                    dict(
                        case_id=case,
                        record_id=key,
                        field=field,
                        expected=a,
                        observed=b,
                        agreement=a == b if ok is None else ok,
                    )
                )

            test("decision", x["decision"], r["decision"])
            if i <= 15:
                reason = (
                    ["Missing structure"] * 2
                    + ["Invalid molecular syntax"] * 5
                    + ["Explicit valence"] * 3
                    + ["mapped atoms or radicals"] * 2
                    + [
                        "ChEMBL exclusion",
                        "organic element policy",
                        "Unresolved multicomponent",
                    ]
                )[i - 1]
                test("reason_class", reason, r["reason"], reason in r["reason"])
            if x["identity"]:
                test("identity", x["identity"], r["standardized_smiles"])
                if r["standardized_smiles"] == N:
                    continue
                g = Chem.MolFromSmiles(x["expected_parent"])
                m = Chem.MolFromSmiles(r["standardized_smiles"])
                test(
                    "bidirectional_graph",
                    True,
                    g.HasSubstructMatch(m, useChirality=True)
                    and m.HasSubstructMatch(g, useChirality=True)
                    and g.GetNumBonds() == m.GetNumBonds(),
                )
                test(
                    "isotopes",
                    json.loads(x["isotopes"]),
                    sorted(a.GetIsotope() for a in m.GetAtoms() if a.GetIsotope()),
                )
                test("inchikey", x["inchikey"], r["inchikey"])
            if x["specified_sites"]:
                test(
                    "unspecified_sites", x["unspecified_sites"], r["unspecified_count"]
                )
                test(
                    "specified_sites",
                    int(x["specified_sites"]),
                    sum(
                        str(t.specified) == "Specified"
                        for t in Chem.FindPotentialStereo(m)
                    ),
                )
            for k in ("score", "representative", "scaffold", "within_group_rank"):
                if x[k]:
                    test(
                        k,
                        "" if x[k] == "<empty>" else x[k],
                        r["derived_rank" if k == "within_group_rank" else k],
                    )
            if x["MW"]:
                vals = {k: float(r[k]) for k in eng.FIELDS}
                for k, b in vals.items():
                    a = float(x[k])
                    ok = (
                        abs(a - b) <= 1e-8 + abs(a) * 1e-10
                        if k in ("LogP", "MW", "MR", "TPSA", "Fsp3")
                        else a == b
                    )
                    test(k, a, b, ok)
                for k, rule in cfg["rules"].items():
                    bad = failures(vals, rule["limits"])
                    predicted = x[k + "_standalone"].split()
                    expected = predicted[0]
                    call = "fail" if bad else "pass"
                    test(k + "_standalone", expected, call)
                    test(
                        k + "_fields",
                        sorted(predicted[1].split(",")) if len(predicted) > 1 else [],
                        sorted(bad),
                    )
                    if r[k] != N:
                        test(k, expected, r[k])
                        test(
                            k + "_failed",
                            sorted(bad),
                            sorted(json.loads(r[k + "_failed"])),
                        )
            if x["PAINS"]:
                for k in ("PAINS", "BRENK"):
                    test(
                        k,
                        sorted(json.loads(x[k])),
                        sorted(json.loads(r[k + "_matches"])),
                    )
                    test(k + "_count", x[k + "_count"], r[k + "_count"])

    save("Reproducibility_Results", repro)
    cases = []
    for c in dict.fromkeys(x["case_id"] for x in gold):
        group = [x for x in gold if x["case_id"] == c]
        errors = [
            z["field"] for z in checks if z["case_id"] == c and not z["agreement"]
        ]
        cases.append(
            dict(
                case_id=c,
                category=group[0]["category"],
                records=len(group),
                passed=not errors,
                discrepancies="|".join(errors),
            )
        )
    save("Cases", cases)


if __name__ == "__main__":
    if sys.argv[1] == "check":
        print(verify()["config_id"])
    else:
        if sys.argv[1] == "run":
            run_validation()
        analyze_validation()
