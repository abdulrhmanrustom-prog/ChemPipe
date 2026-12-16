"""Run only after complete library and target analyses. No chemical configuration overrides."""

import sys, time, sqlite3
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import contextlib
import numpy as np
import psutil
import shutil
from rdkit import Chem
from common import (
    C,
    eng,
    get,
    now,
    progress,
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
from rdkit import DataStructs
from rdkit.Chem import rdFingerprintGenerator
from rdkit.SimDivFilters.rdSimDivPickers import MaxMinPicker
from chemworkflow.selection import select

V = verify()
assert (
    psutil.virtual_memory().available > 2 * 10**9
    and shutil.disk_usage(".").free > 5 * 10**9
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
A = root / "COCONUT"
assert valid(root / "LIT_PCBA" / "aggregate")
assert valid(A / "results")
wf = get(A / "output/Workflow.json")
assert wf["workflow_id"] == V["config_id"]
assert (
    wf["run"]["input_sha256"]
    == "788261ff514c963a1662b38c680b7ebb3f549706632a28478d72490d815057cb"
)
assert (
    wf["run"]["records"] == 738793
    and get(A / "acquisition.json")["sha256"]
    == "157a3872a122efca14d948b84b48bd9fb854c6e248de0dcf0a32fc68d85069d3"
)
pool = A / "results/E3A_Pre_Scaffold_Eligible_Pool.csv"
assert sha(pool) == "b1ee400ce277133c7c81e3fe0cd472b63ab0dc1ecfde7af8f574c4b990fe2fd1"
N = 10000


def rng(seed):
    return np.random.Generator(np.random.PCG64(seed))


keys = sorted(r["CW_standardized_smiles"] for r in rows(pool))
assert len(keys) == len(set(keys)) >= N
sample = {keys[i] for i in rng(400000).choice(len(keys), N, replace=False)}
mols = sorted(
    (r for r in rows(pool) if r["CW_standardized_smiles"] in sample),
    key=lambda r: r["CW_standardized_smiles"],
)
assert len(mols) == N
write("E4_Eligible_Compounds.csv", mols)
save(
    "sample.json",
    dict(
        source=str(pool.relative_to(root)),
        workflow=V["config_id"],
        pool_sha256=sha(pool),
        pool_size=len(keys),
        seed=400000,
        sha256=sha("E4_Eligible_Compounds.csv"),
    ),
)
del keys, sample
ids = [r["CW_standardized_smiles"] for r in mols]
cores = [r["CW_scaffold"] for r in mols]
scores = np.array([int(r["CW_score"]) for r in mols])
assert set(scores) <= set(range(4))


def apply(order):
    with contextlib.closing(sqlite3.connect(":memory:")) as db:
        db.execute(
            "CREATE TABLE rows(i INTEGER PRIMARY KEY,source TEXT,id TEXT,identity TEXT,grp TEXT,result TEXT,core TEXT,score INTEGER)"
        )
        db.executemany(
            "INSERT INTO rows VALUES (?,?,?,?,?,?,?,?)",
            (
                (
                    j,
                    str(i),
                    mols[i]["identifier"],
                    ids[i],
                    ids[i],
                    "{}",
                    cores[i],
                    int(scores[i]),
                )
                for j, i in enumerate(order)
            ),
        )
        select(
            db,
            eng.recommended()["cap"],
            lambda *a: None,
            lambda r, *a: r.update(lost=True),
        )
        return np.array(
            [
                int(i)
                for (i,) in db.execute("select source from rows where result='{}'")
            ],
            dtype=int,
        )


def corecount(indices):
    return C(cores[i] for i in indices if cores[i])


tic = time.perf_counter()
chosen = apply(range(N))
sec = time.perf_counter() - tic
K = len(chosen)
rawcounts = corecount(range(N))
assert K == sum(min(3, x) for x in rawcounts.values()) + cores.count("")
assert corecount(chosen) == C({k: min(3, v) for k, v in rawcounts.items()})
gen = rdFingerprintGenerator.GetMorganGenerator(
    radius=2, fpSize=2048, includeChirality=False
)
fps = [gen.GetFingerprint(Chem.MolFromSmiles(s)) for s in ids]


def selections():
    yield "ChemPipe", 0, chosen, sec
    for seed in range(410001, 410101):
        t = time.perf_counter()
        idx = rng(seed).choice(N, K, replace=False)
        yield "Random", seed, idx, time.perf_counter() - t
    for seed in range(420001, 420002):
        t = time.perf_counter()
        first = int(rng(seed).integers(N))
        idx = np.array(list(MaxMinPicker().LazyBitVectorPick(fps, N, K, [first], seed)))
        yield "MaxMin", seed, idx, time.perf_counter() - t


if not Path("selections.json").exists():
    picks = []
    for mode, seed, idx, seconds in selections():
        assert len(set(idx)) == len(idx) == K
        picks.append(
            dict(method=mode, seed=seed, seconds=seconds, indices=idx.tolist())
        )
    save("selections.json", dict(sample=sha("E4_Eligible_Compounds.csv"), picks=picks))
state = get("selections.json")
assert (
    state["sample"] == sha("E4_Eligible_Compounds.csv")
    and state["picks"][0]["indices"] == chosen.tolist()
)
picks = state["picks"]
assert len(picks) == 102
progress("4 selections", "sample.json", "selections.json", note=str(K))
# Exact unique pair distances from a symmetric matrix. Histogram is lossless.
cache = Path("cache")
cache.mkdir(exist_ok=True)
if not valid(cache):
    sim = np.lib.format.open_memmap(
        cache / "similarity.npy", mode="w+", dtype="float64", shape=(N, N)
    )
    for i in range(N):
        vals = DataStructs.BulkTanimotoSimilarity(fps[i], fps[: i + 1])
        sim[i, : i + 1] = sim[: i + 1, i] = vals
    sim.flush()
    levels = set()
    for i in range(0, N, 128):
        levels.update(np.unique(1 - sim[i : i + 128]))
    levels = np.array(sorted(levels))
    np.save(cache / "levels.npy", levels)
    matrix = np.lib.format.open_memmap(
        cache / "codes.npy", mode="w+", dtype="uint32", shape=(N, N)
    )
    for i in range(0, N, 128):
        matrix[i : i + 128] = np.searchsorted(levels, 1 - sim[i : i + 128])
    matrix.flush()
    del matrix, sim
    save(cache / "sample.json", get("sample.json"))
    seal(cache)
assert get(cache / "sample.json") == get("sample.json")
sim = np.load(cache / "similarity.npy", mmap_mode="r")
levels = np.load(cache / "levels.npy")
matrix = np.load(cache / "codes.npy", mmap_mode="r")


def pairs(ix):
    hist = np.zeros(len(levels), dtype=np.int64)
    for i in range(0, len(ix), 128):
        hist += np.bincount(
            matrix[np.ix_(ix[i : i + 128], ix)].ravel(), minlength=len(levels)
        )
    hist[0] -= len(ix)
    assert not np.any(hist % 2)
    hist //= 2
    n = hist.sum()
    assert n == K * (K - 1) // 2
    return np.dot(levels, hist) / n


dest = Path("results")
dest.mkdir(exist_ok=True)


def f(s):
    return dest / ("E4_" + s + ".csv")


metrics = []
with contextlib.ExitStack() as stack:
    cov = writer(stack, f("Structural_Coverage"), ["method", "seed", "similarity"])
    freq = writer(
        stack,
        f("Scaffold_Frequencies"),
        [
            "method",
            "seed",
            "scaffold",
            "rank",
            "frequency",
            "fraction_scaffolds",
            "fraction_cyclic_molecules",
        ],
    )

    def curve(label, counts):
        n = sum(counts.values())
        cum = 0
        for rank, (k, c) in enumerate(
            sorted(counts.items(), key=lambda x: (-x[1], x[0])), 1
        ):
            cum += c
            freq(
                dict(
                    **label,
                    scaffold=k,
                    rank=rank,
                    frequency=c,
                    fraction_scaffolds=rank / len(counts),
                    fraction_cyclic_molecules=cum / n,
                )
            )

    curve(dict(method="Input", seed=0), rawcounts)
    for t, pick in enumerate(picks):
        ix = np.array(pick["indices"])
        label = {k: pick[k] for k in ("method", "seed")}
        mask = np.zeros(N, dtype=bool)
        mask[ix] = True
        ix.sort()
        nearest = np.ones(N)
        removed = np.where(~mask)[0]
        for j in range(0, len(removed), 128):
            chunk = removed[j : j + 128]
            nearest[chunk] = sim[np.ix_(chunk, ix)].max(axis=1)
        for value in nearest[removed]:
            cov(dict(**label, similarity=value))
        cc = corecount(ix)
        curve(label, cc)
        metrics.append(
            dict(
                **label,
                K=K,
                unique_scaffolds=len(cc),
                retention=len(cc) / len(rawcounts),
                max_frequency=max(cc.values()),
                mean_distance=pairs(ix),
                mean_score=np.mean(scores[ix]),
                mean=np.mean(nearest),
                removed_mean=np.mean(nearest[removed]),
            )
        )
write(f("Diversity_Metrics"), metrics)
seal(dest)
