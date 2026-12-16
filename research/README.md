# Reproducing the ChemPipe Study

Run commands from the repository root. The [manifest](data/manifest.json) records source URLs, acquisition dates, checksums and software versions.

## Data

- **Chemical validation** — [Reference cases](data/Reference_Dataset.csv) and [expected outcomes](data/Expected_Results.csv) are included.
- **[COCONUT](https://coconut.naturalproducts.net/download)** — December 2026 CSV, retrieved 12 December 2026.
- **[LIT-PCBA](https://drugdesign.unistra.fr/LIT-PCBA/index.html)** — Full archive, 15 targets, retrieved 12 December 2026.
- **[PubChem](https://ftp.ncbi.nlm.nih.gov/pubchem/Compound/Extras/CID-SMILES.gz)** — The CID–SMILES export changes over time. Run `python research/reproduce.py samples` to reconstruct all four nested inputs from the included 11 December 2026 sample.

## Experiments

| Experiment | Description | Figure | Table |
|---|---|---|---|
| 2 | Chemical validation and reproducibility | 2 | 2 |
| 3 | Chemical library reduction and known-active compound retention | 3 | 3, 4 |
| 4 | Structural diversity and representation | 4 | 5 |
| 5 | Computational performance and scalability | 5 | 6 |

## Installation

Use a clean Python 3.12 environment with Arial installed. Outside Windows, set `ARIAL_DIR` to the folder containing `arial.ttf`, `arialbd.ttf` and `ariali.ttf`. Matplotlib must also be able to find Arial.

```sh
python -m pip install -r research/requirements.txt
```

## Reproduction

**Render from saved results.** The following command verifies file hashes and writes nine PDFs to `research/generated/`. Replace `all` with an experiment number for a single experiment. No molecular processing is required.

```sh
python research/reproduce.py all
```

**Recalculate benchmark metrics.** `python research/reproduce.py 5` checks the published summaries against the [20 recorded runs](data/Benchmark_Workflows.zip) and renders Figure 5 and Table 6. This step also runs with `all`. It does not repeat the timings. The [benchmark source archive](data/Benchmark_Engines.zip) contains the processing modules, settings and dependencies for each recorded engine. Hardware records are incomplete.

**Rerun Experiments 2–4 from inputs.** Start in a fresh checkout with at least 60 GB free. Keep the rendering environment active and create a separate environment for the [frozen engine](scripts/chemworkflow/) using CPython 3.12.10. On macOS or Linux replace `.chemworkflow-env/Scripts/python.exe` with `.chemworkflow-env/bin/python`.

```sh
python -m venv .chemworkflow-env
.chemworkflow-env/Scripts/python.exe -m pip install -r requirements.txt
python research/reproduce.py all --replay .chemworkflow-env/Scripts/python.exe
```

Replay downloads and verifies the two library archives automatically. For offline use, run `python research/reproduce.py stage`, place `COCONUT/coconut_csv-12-2026.zip` and `LIT_PCBA/full_data.tgz` under `research/generated/study/` and append `--offline` to the replay command. Experiment 4 requires Experiment 3.

**Reuse existing outputs.** Replay resumes from completed processing files in the same study directory. To compare existing analysis results with manuscript values without processing molecules, run `python research/reproduce.py all --verify`. The raw chemistry outputs are generated during replay and are not bundled.
