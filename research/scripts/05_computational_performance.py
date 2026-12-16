"""Verify archived benchmark summaries from the twenty completed JSON exports."""

from pathlib import Path

data = Path(__file__).resolve().parents[1] / "data"
import csv, json, zipfile, hashlib, math
import pandas as pd


def rows(name):
    with (data.parent / "results" / name).open(encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def equal(a, b):
    assert math.isclose(float(a), float(b), rel_tol=1e-10, abs_tol=1e-10), (a, b)


runs = rows("Figure_5_Processing_Times.csv")
times = rows("Figure_5_Stage_Times.csv")
ids = set()
with zipfile.ZipFile(data / "Benchmark_Workflows.zip") as archive:
    assert len(archive.namelist()) == len(runs) == 20
    for src, table in zip(
        json.loads((data / "manifest.json").read_bytes())["PubChem"]["samples"],
        rows("Table_6_Computational_Performance_and_Scalability.csv"),
        strict=True,
    ):
        n = src["records"]
        assert table["records"] == n and table["n"] == "5"
        obs = []
        stages = [x for x in times if x["N"] == n]
        for i in range(1, 6):
            w = json.loads(archive.read(f"{n}/Run_{i}.json"))
            r = w["run"]
            canonical = json.dumps(
                w["configuration"], sort_keys=True, separators=(",", ":")
            ).encode()
            assert hashlib.sha256(canonical).hexdigest() == w["workflow_id"]
            assert (r["workers"], r["chunk"]) == (1, 256)
            assert w["configuration"]["versions"]["engine"] == (
                "0.1.4" if n == "1000000" else "0.1.1"
            )
            ids.add(r["run_id"])
            assert r["status"] == "complete" and r["input_sha256"] == src["sha256"]
            assert r["records"] == int(n) and r["retained"] == int(table["retained"])
            row = next(
                x for x in runs if x["records"] == n and int(x["replicate"]) == i
            )
            rate = int(n) / r["seconds"]
            equal(rate, r["records_per_second"])
            values = [r["seconds"], rate, r["sampled_process_peak_rss_bytes"] / 2**20]
            equal(values[0], row["seconds"])
            equal(max(map(int, r["scaffold_frequency_after"])), table["after"])
            equal(100 * (int(n) - r["retained"]) / int(n), table["excluded_pct"])
            labels = {"alerts": "Structural alerts", "duplicates": "Duplicate removal"}
            assert [labels.get(k, k[0].upper() + k[1:]) for k in r["stages"]] + [
                "Unassigned"
            ] == [x["stage"] for x in stages]
            seconds = [x["seconds"] for x in r["stages"].values()]
            seconds.append(r["seconds"] - sum(seconds))
            obs.append(values + seconds)
        for i, (avg, sd) in enumerate(
            [("runtime_s", "sd_s"), ("rate", "sd_rate"), ("rss_MiB", "sd_MiB")]
        ):
            values = [x[i] for x in obs]
            equal(pd.Series(values).mean(), table[avg])
            equal(pd.Series(values).std(ddof=1), table[sd])
        for j, stage in enumerate(stages, 3):
            equal(pd.Series(x[j] for x in obs).mean(), stage["mean_s"])
            equal(
                pd.Series(100 * x[j] / x[0] for x in obs).mean(),
                stage["mean_pct_runtime"],
            )
        print(n, "verified", w["workflow_id"])
assert len(ids) == 20
