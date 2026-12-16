"""Check replay outputs against frozen display data. Does not run ChemPipe."""

from pathlib import Path

root = Path(__file__).resolve().parents[1] / "results"
import numpy as np
import json
import csv
from collections import defaultdict


def stream(path):
    with path.open(encoding="utf-8-sig", newline="") as f:
        yield from csv.DictReader(f)


def read(path):
    return list(stream(path))


def close(a, b):
    np.testing.assert_allclose(
        np.asarray(a, float), np.asarray(b, float), rtol=1e-10, atol=1e-12
    )


def table(i):
    return read(
        root
        / {
            3: "Table_3_COCONUT_Chemical_Library_Reduction.csv",
            4: "Table_4_LIT_PCBA_Known_Active_Compound_Retention.csv",
            5: "Table_5_Structural_Diversity_and_Representation.csv",
            6: "Table_6_Computational_Performance_and_Scalability.csv",
        }[i]
    )


def plot(name):
    return read(
        root
        / (
            {
                "Validation": "Figure_2_Case_Agreement",
                "COCONUT": "Figure_3_COCONUT_Attrition",
                "Targets": "Figure_3_LIT_PCBA_Retention",
                "CSFP": "Figure_4_Cumulative_Scaffold_Frequency",
                "Excluded_ECDF": "Figure_4_Excluded_Nearest_Similarity",
                "Runs": "Figure_5_Processing_Times",
                "Stage_times": "Figure_5_Stage_Times",
            }[name]
            + ".csv"
        )
    )


def validation(folder):
    def load(key):
        return read(folder / f"E2_{key}.csv")

    cases = load("Cases")
    assert [x["case_id"] for x in cases if x["passed"] == "False"] == ["E2-013"]
    for row in plot("Validation"):
        group = [x for x in cases if row["category"] in ("Overall", x["category"])]
        close(
            [
                len(group),
                sum(int(x["records"]) for x in group),
                sum(x["passed"] == "True" for x in group),
            ],
            [row[k] for k in ("cases", "records", "corrected")],
        )
    comparisons = load("Reproducibility_Results")
    repeat = [x for x in comparisons if x["run"].endswith(("-r1", "-r2"))]
    ordered = [x for x in comparisons if not x["run"].endswith(("-r1", "-r2"))]
    layout = json.loads((root / "Manuscript_Tables.json").read_bytes())[0]["rows"]
    for summary, group, key in zip(
        layout,
        [cases, repeat, ordered],
        ["passed", "identical", "identical"],
        strict=True,
    ):
        matches = sum(x[key] == "True" for x in group)
        assert summary[1:] == [
            f"{len(group):,}",
            f"{matches:,}",
            f"{100 * matches / len(group):.2f}",
        ]
    assert all(x["identical"] == x["same_set"] == "True" for x in comparisons)
    assert sum(x["passed"] == "True" for x in cases) == 149 and len(cases) == 150


def libraries(a, b):
    for x, y in zip(read(a / "E3A_Stage_Attrition.csv"), plot("COCONUT"), strict=True):
        for key in y:
            if key == "stage":
                assert x[key] == y[key]
            else:
                close(x[key], y[key])
    summary = read(a / "E3A_Dataset_Summary.csv")[0]
    t = table(3)
    for k, r in zip(
        [
            "input_records",
            "standardized identities",
            "eligible",
            "retained",
            "record_reduction_pct",
        ],
        t,
    ):
        close(summary[k], r["value"])
    alerts = {x["category"]: int(x["count"]) for x in read(a / "E3A_Alert_Summary.csv")}
    close(
        [
            int(summary["nonempty_scaffolds"]),
            alerts["PAINS only"] + alerts["both"],
            alerts["BRENK only"] + alerts["both"],
        ],
        [x["numerator"] for x in t[5:]],
    )
    denominator = next(
        int(x["entering"]) for x in plot("COCONUT") if x["stage"] == "alerts"
    )
    close(denominator, alerts["evaluated"])
    for item, base in zip(
        t[5:], [summary["nonempty_scaffolds"], denominator, denominator], strict=True
    ):
        close(item["denominator"], base)
        close(item["value"], 100 * int(item["numerator"]) / int(base))
    rows = read(b / "E3B_Target_Level_Results.csv")
    for x, y in zip(rows, plot("Targets"), strict=True):
        for k, v in y.items():
            if x[k] != v:
                close(x[k], v)
    t = table(4)
    values = [len(rows)]
    for i, k in enumerate(
        [
            "library_retention",
            "active_retention",
            "enrichment",
            "A_difference",
            "B_difference",
        ],
        1,
    ):
        v = np.array([float(x[k]) for x in rows]) * (1 if i == 3 else 100)
        values.append(np.median(v))
        if i <= 2:
            close(np.quantile(v, [0.25, 0.75]), [t[i]["q1"], t[i]["q3"]])
    values.extend(
        sum(float(x[k]) > 0 for x in rows) for k in ("A_difference", "B_difference")
    )
    close(values, [x["value"] for x in t])


def diversity(folder):
    def selected(x):
        return x["method"] != "MaxMin" or int(x["seed"]) == 420001

    m = [x for x in read(folder / "E4_Diversity_Metrics.csv") if selected(x)]
    assert len(m) == 102 and all(int(x["K"]) == 8056 for x in m)
    for row in table(5):
        a = np.array([float(x[row["metric"]]) for x in m])
        close(
            [a[0], a[1:-1].mean(), *np.quantile(a[1:-1], [0.025, 0.975]), a[-1]],
            list(row.values())[1:],
        )
    grid = np.linspace(0, 1, 1001)
    for key, name in [
        ("Scaffold_Frequencies", "CSFP"),
        ("Structural_Coverage", "Excluded_ECDF"),
    ]:
        groups = defaultdict(list)
        for x in stream(folder / f"E4_{key}.csv"):
            if not selected(x) or x.get("retained") == "True":
                continue
            groups[x["method"], int(x["seed"])].append(
                float(x.get("similarity", x.get("fraction_cyclic_molecules")))
            )

        def curve(k):
            a = groups[k]
            if name == "CSFP":
                return np.r_[0.0, a][np.floor(grid * len(a) + 1e-10).astype(int)]
            return np.searchsorted(np.sort(a), grid, side="right") / len(a)

        random = np.array([curve(("Random", i)) for i in range(410001, 410101)])
        bands = [random.mean(axis=0), *np.quantile(random, [0.025, 0.975], axis=0)]
        rows = plot(name)
        if name == "CSFP":
            for method, seed in [("Input", 0), ("ChemPipe", 0), ("MaxMin", 420001)]:
                z = [x for x in rows if x["method"] == method]
                close([x["scaffold_fraction"] for x in z], np.linspace(0, 1, len(z)))
                close(
                    [x["cyclic_molecule_fraction"] for x in z],
                    np.r_[0.0, groups[method, seed]],
                )
            rows = [x for x in rows if x["method"] == "Random"]
            cols = [
                "scaffold_fraction",
                "cyclic_molecule_fraction",
                "random_p025",
                "random_p975",
            ]
        else:
            for k in [("ChemPipe", 0), ("MaxMin", 420001)]:
                close([x[k[0]] for x in rows], curve(k))
            cols = ["x", "Random", "low", "high"]
        for col, expected in zip(cols, [grid, *bands]):
            close([x[col] for x in rows], expected)
