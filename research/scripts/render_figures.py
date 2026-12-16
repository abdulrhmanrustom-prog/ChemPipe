"""Draw only the existing ChemPipe results. All panel dimensions are in mm."""

from pathlib import Path
import sys
import matplotlib as mpl

mpl.use("Agg")
from matplotlib import pyplot as plt, font_manager
from matplotlib.transforms import Bbox
import numpy as np
import pandas as pd

here = Path(__file__).resolve().parents[1] / "results"
base = here.parent / "generated"
base.mkdir(exist_ok=True, parents=True)
style = here.parent / "scripts/publication.mplstyle"
plt.style.use(style)
font_manager.findfont("Arial", fallback_to_default=False)
blue = "#4477AA"
green = "#338756"
red = "#C65360"
gray = "#AAAAAA"
inputs = {
    "Validation": "Figure_2_Case_Agreement.csv",
    "COCONUT": "Figure_3_COCONUT_Attrition.csv",
    "Targets": "Figure_3_LIT_PCBA_Retention.csv",
    "CSFP": "Figure_4_Cumulative_Scaffold_Frequency.csv",
    "Excluded_ECDF": "Figure_4_Excluded_Nearest_Similarity.csv",
    "Runs": "Figure_5_Processing_Times.csv",
    "Stage_times": "Figure_5_Stage_Times.csv",
    "Table6": "Table_6_Computational_Performance_and_Scalability.csv",
}
figures = {
    2: "Figure_2_Chemical_Validation_and_Reproducibility",
    3: "Figure_3_Chemical_Library_Reduction_and_Known_Active_Retention",
    4: "Figure_4_Structural_Diversity_and_Representation",
    5: "Figure_5_Computational_Performance_and_Scalability",
}


def data(name):
    return pd.read_csv(here / inputs[name], float_precision="round_trip")


def canvas(cols, rows, width, height):
    global fig, boxes
    w, h = width / 25.4, height / 25.4
    fig = plt.figure(figsize=(cols * w, rows * h))
    boxes = [
        Bbox.from_bounds(i * w, (rows - 1 - j) * h, w, h)
        for j in range(rows)
        for i in range(cols)
    ]


def panel(i, left, bottom, right, top, note=""):
    b = boxes[i]
    w, h = fig.get_size_inches() * 25.4
    x, y = b.x0 * 25.4, b.y0 * 25.4
    if len(boxes) > 1:
        fig.text(
            (x + 1.5) / w,
            (y + b.height * 25.4 - 4.5) / h,
            "ABCD"[i],
            size=11,
            weight="bold",
            va="center",
        )
        if note:
            fig.text(
                (x + 9) / w, (y + b.height * 25.4 - 4.5) / h, note, size=9, va="center"
            )
    return fig.add_axes(
        [
            (x + left) / w,
            (y + bottom) / h,
            (b.width * 25.4 - left - right) / w,
            (b.height * 25.4 - top - bottom) / h,
        ]
    )


def key(a, n):
    return a.legend(loc="lower center", bbox_to_anchor=(0.5, 1.014), ncol=n)


def export(number, shared=None):
    if shared:
        for axes in fig.axes[2:]:
            axes.get_legend().set_visible(False)
    fig.savefig(base / (figures[number] + ".pdf"))
    plt.close(fig)


if "2" in sys.argv[1:]:
    q = data("Validation").query("category != 'Overall'")
    assert len(q) == 8
    canvas(1, 1, 180, 78)
    a = panel(0, 57, 14, 6, 10)
    y = np.arange(len(q))
    a.barh(y, q.corrected, 0.53, color=blue, label="Passed")
    a.barh(y, q.cases - q.corrected, 0.53, left=q.corrected, color=red, label="Failed")
    for j, r in enumerate(q.itertuples()):
        a.text(r.cases + 0.50, j, f"{r.corrected}/{r.cases}", va="center", size=8.5)
    a.set(
        yticks=y,
        yticklabels=q.category,
        ylim=(7.6, -0.6),
        xticks=np.arange(0, 31, 5),
        xlim=(0, 34),
        xlabel="Number of validation cases",
    )
    a.tick_params(axis="y", length=0, pad=5)
    key(a, 2)
    export(2)

if "3" in sys.argv[1:]:
    canvas(2, 2, 90, 101)
    q = data("COCONUT")
    t = data("Targets")
    assert len(t) == 15 and t.target.is_unique
    a = panel(0, 30, 15, 4, 12)
    names = [
        "Original input",
        "Input validation",
        "Standardization",
        "Duplicate removal",
        "Lipinski filter",
        "Veber filter",
        "Scaffold selection\n(final library)",
    ]
    stages = [
        "validation",
        "standardization",
        "duplicates",
        "Lipinski",
        "Veber",
        "selection",
    ]
    assert q.loc[q.stage == "selection", "remaining"].item() == q.remaining.iloc[-1]
    assert q.loc[~q.stage.isin(stages), "excluded"].eq(0).all()
    v = np.r_[q.entering.iloc[0], q.set_index("stage").loc[stages, "remaining"]]
    a.barh(np.arange(len(v)), v, 0.42, color=green)
    for j, x in enumerate(v):
        a.text(x + 14000, j, f"{x:,}", va="center", fontsize=8)
    a.set(
        yticks=range(7),
        yticklabels=names,
        ylim=(6.65, -0.6),
        xlim=(0, 1020000),
        xticks=np.arange(5) * 200000,
        xticklabels=[0, 200, 400, 600, 800],
        xlabel="COCONUT compounds (thousands)",
    )
    a.tick_params(axis="y", length=0, pad=4)
    y = np.arange(15)
    for i, p in enumerate([None, "A_", "B_"], 1):
        a = panel(i, 19, 15, 5, 12)
        obs = 100 * (t.active_retention if not p else t[p + "observed"])
        other = 100 * (t.library_retention if not p else t[p + "mean"])
        a.barh(
            y - 0.165,
            obs,
            0.275,
            color=blue,
            label="Known actives" if not p else "ChemPipe",
        )
        a.barh(
            y + 0.165,
            other,
            0.275,
            color=("#E49B45" if not p else gray),
            label="All identities" if not p else "Random mean",
        )
        if p:
            lo = 100 * t[p + "p025"]
            hi = 100 * t[p + "p975"]
            assert (lo <= other).all() and (other <= hi).all()
            a.errorbar(
                other,
                y + 0.165,
                xerr=[other - lo, hi - other],
                fmt="none",
                ecolor="black",
                elinewidth=2,
                capsize=1.9,
                capthick=2,
                clip_on=False,
            )
        a.set(
            yticks=y,
            yticklabels=t.target,
            ylim=(14.56, -0.56),
            xlim=(0, 100),
            xticks=np.arange(0, 101, 20),
            xlabel=[
                "Identity retention (%)",
                "Whole-workflow active retention (%)",
                "Scaffold-stage active retention (%)",
            ][i - 1],
        )
        a.tick_params(axis="y", length=0, pad=4)
        key(a, 2)
    handles, labels = a.get_legend_handles_labels()
    shared = fig.legend(
        handles, labels, loc="center", bbox_to_anchor=(0.5, 0.456), ncol=2
    )
    export(3, shared)

if "4" in sys.argv[1:]:
    canvas(2, 1, 90, 86)
    for i in range(2):
        a = panel(i, 17, 15, 5, 16)
        q = data(["CSFP", "Excluded_ECDF"][i])
        for m, c, ls in [
            ("Input", "#898989", (0, (2, 3))),
            ("ChemPipe", blue, "-"),
            ("Random", "#323232", (0, (6, 3))),
            ("MaxMin", red, (0, (7, 2.5, 2, 2.5))),
        ]:
            if i and m == "Input":
                continue
            z = q if i else q[q.method == m]
            x = z.x if i else z.scaffold_fraction
            v = z[m] if i else z.cyclic_molecule_fraction
            if m == "Random":
                lo, hi = (z.low, z.high) if i else (z.random_p025, z.random_p975)
                a.fill_between(
                    x, lo, hi, step="post", alpha=0.35, color="#87759B", lw=0
                )
            assert x.iloc[-1] == 1 and v.iloc[-1] == 1
            a.step(x, v, where="post", color=c, ls=ls, label=m, clip_on=False)
        if i:
            # Show the actual shared final coordinate. Do not add a point or extrapolate the step function.
            a.scatter(
                x.iloc[-1],
                v.iloc[-1],
                s=19,
                color="black",
                linewidths=0,
                zorder=6,
                clip_on=False,
            )
        a.set(
            xlim=(0, 1),
            ylim=(0, 1),
            xlabel=["Cumulative fraction of scaffolds", "Nearest Tanimoto similarity"][
                i
            ],
            ylabel=[
                "Cumulative fraction of cyclic identities",
                "Cumulative fraction of excluded identities",
            ][i],
        )
        key(a, 3 if i else 2)
    export(4)

if "5" in sys.argv[1:]:
    q = data("Table6")
    z = data("Runs")
    labs = ["1K", "10K", "100K", "1M"]
    x = np.arange(4)
    assert (q.n == 5).all() and len(z) == 20
    canvas(2, 2, 90, 87)
    a = panel(0, 18, 15, 5, 12)
    a.set_yscale("log")
    a.set_ylim(4, 15500)
    for j, N in enumerate(q.records):
        times = z.loc[z.records == N, "seconds"]
        assert len(times) == 5
        a.scatter(
            j + np.array([-0.25, -0.17, -0.09, 0.10, 0.18]),
            times,
            s=9,
            facecolors="white",
            edgecolors="black",
            lw=0.8,
            label="Run" if j == 0 else None,
            zorder=3,
        )
    a.errorbar(
        x,
        q.runtime_s,
        yerr=q.sd_s,
        fmt="o-",
        ms=4,
        mew=0,
        color=blue,
        ecolor="black",
        capsize=2.6,
        elinewidth=2,
        label="Mean ± SD",
        zorder=4,
    )
    # Keep SD caps independent of the filled marker edge.
    for cap in a.containers[-1].lines[1]:
        cap.set_markeredgewidth(2)
    a.set(
        xticks=x,
        xticklabels=labs,
        xlim=(-0.46, 3.46),
        xlabel="Input compounds",
        ylabel="Processing time (s)",
    )
    a.set_yticks([10, 100, 1000, 10000], ["10", "100", "1,000", "10,000"])
    a.minorticks_off()
    key(a, 2)
    for i, mu, sd, label, lim in [
        (1, "rate", "sd_rate", "Throughput (compounds/s)", 160),
        (2, "rss_MiB", "sd_MiB", "Sampled peak RSS (MiB)", 100),
    ]:
        a = panel(i, 18, 15, 5, 12)
        a.bar(
            x,
            q[mu],
            width=0.49,
            color=[blue, green][i - 1],
            yerr=q[sd],
            error_kw=dict(ecolor="black", elinewidth=2, capsize=3, capthick=2),
        )
        a.set(
            xticks=x,
            xticklabels=labs,
            xlim=(-0.52, 3.52),
            xlabel="Input compounds",
            ylabel=label,
            ylim=(0, lim),
        )
    a = panel(3, 18, 15, 5, 26)
    s = (
        data("Stage_times")
        .pivot(index="N", columns="stage", values="mean_pct_runtime")
        .loc[q.records]
    )
    other = [
        "Duplicate removal",
        "Lipinski",
        "Veber",
        "Ghose",
        "Egan",
        "Muegge",
        "Ranking",
        "Selection",
        "Export",
    ]
    bottom = np.zeros(4)
    for stage, c in zip(
        [
            "Validation",
            "Standardization",
            "Descriptors",
            "Structural alerts",
            "Scaffolds",
            "Other stages",
            "Unassigned",
        ],
        ["#87C9B3", blue, "#DCAC50", "#A95462", "#8462A1", "#303438", "#CBCBCB"],
    ):
        val = (
            s[other].sum(axis=1).values if stage == "Other stages" else s[stage].values
        )
        a.bar(x, val, 0.50, bottom=bottom, label=stage, color=c)
        bottom += val
    assert np.allclose(bottom, 100)
    a.set(
        xticks=x,
        xticklabels=labs,
        ylim=(0, 100),
        xlim=(-0.52, 3.52),
        xlabel="Input compounds",
        ylabel="Share of runtime (%)",
    )
    a.legend(
        loc="lower center",
        bbox_to_anchor=(0.47, 1.05),
        ncol=3,
        handlelength=1,
        columnspacing=0.8,
        handletextpad=0.4,
    )
    export(5)
