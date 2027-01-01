"""Deterministic publication figures built only from the compact study data."""

from __future__ import annotations

import argparse
import json
import os

from common import FIG, HERE, OUT, csv_rows

os.environ.setdefault("MPLCONFIGDIR", str(HERE / ".mplcache"))
os.environ["MPLBACKEND"] = "Agg"
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib import colors, ticker  # noqa: E402
import numpy as np  # noqa: E402

INK = "#152e42"
SUB = "#405a70"
FAINT = "#deE6eb"
GRAY = "#8da3b2"
BLUE = "#215d97"
TEAL = "#00796e"
RED = "#b23a30"
GOLD = "#a46308"
SKY = "#98b9d2"
PURPLE = "#684595"
WHITE = "#ffffff"
HEAT = colors.LinearSegmentedColormap.from_list(
    "scores", [RED, "#f4b19a", "#fbfaf5", "#92d4ce", TEAL]
)

plt.rcParams.update(
    {
        "font.family": "DejaVu Sans",
        "font.size": 10,
        "text.color": INK,
        "axes.titlecolor": INK,
        "axes.labelcolor": SUB,
        "xtick.color": SUB,
        "ytick.color": INK,
        "axes.titlesize": 12,
        "axes.titleweight": 600,
        "axes.titlepad": 15,
        "axes.spines.top": False,
        "axes.spines.right": False,
        "axes.spines.left": False,
        "axes.edgecolor": GRAY,
        "axes.axisbelow": True,
        "grid.color": FAINT,
        "xtick.major.size": 0,
        "ytick.major.size": 0,
        "xtick.major.pad": 8,
        "ytick.major.pad": 8,
        "legend.frameon": False,
        "savefig.facecolor": WHITE,
        "savefig.dpi": 170,
        "figure.facecolor": WHITE,
    }
)


def pct(ax, which="x"):
    obj = ax.xaxis if which == "x" else ax.yaxis
    obj.set_major_formatter(ticker.PercentFormatter(1, 0))


def header(fig, title, deck):
    fig.text(0.026, 0.945, title, fontsize=17, weight=700, va="top")
    fig.text(0.027, 0.881, deck, fontsize=10.5, va="top", color=SUB)


def save(fig, name, note):
    fig.text(0.027, 0.043, note, color=SUB, fontsize=9, va="bottom")
    FIG.mkdir(exist_ok=True)
    fig.savefig(
        FIG / (name + ".png"), metadata={"Software": "XMage evaluation research"}
    )
    plt.close(fig)


def bar(ax, x, y, low, high, color, *, text="", dark=None):
    ax.plot([low, high], [y, y], color=color, alpha=0.5, lw=3, solid_capstyle="round")
    if dark is not None:
        ax.plot(dark, [y, y], color=color, lw=6, solid_capstyle="round")
    ax.scatter([x], [y], s=66, c=color, zorder=4, ec=WHITE, lw=1.3)
    if text:
        ax.annotate(
            text,
            (x, y),
            xytext=(0, 10),
            ha="center",
            fontsize=9.5,
            weight=600,
            color=color,
            textcoords="offset points",
        )


def history():
    from historical import NAMES, load

    hist = json.loads((OUT / "historical.json").read_text())
    pred = csv_rows(OUT / "historical_predictions.csv")
    loo = csv_rows(OUT / "historical_sensitivity.csv")
    labels = ["Haiku 4.5", "Sonnet 4.5", "Haiku 5.5", "Sonnet 5.5"]
    fig = plt.figure(figsize=(12.4, 6.4))
    header(
        fig,
        "Four observed scores leave six direct matchups untested",
        "Published Claude controllers on 25 shared seeds. The right panel assumes additive log odds.",
    )
    a = fig.add_axes([0.126, 0.195, 0.295, 0.52])
    b = fig.add_axes([0.616, 0.195, 0.344, 0.52])
    for ax, title in [
        (a, "Observed against the script"),
        (b, "Forecast for the first named model"),
    ]:
        ax.set_title(title, loc="left", pad=19)
        ax.grid(axis="x")
        pct(ax)
        ax.axvline(0.5, color=GRAY, ls="--")
    a.set(xlim=(0.46, 1.04), xticks=np.arange(0.5, 1.01, 0.1), ylim=(-0.55, 3.77))
    a.set_yticks(range(4), labels)
    for i, k in enumerate(NAMES):
        x = hist["archive"][k]["conditions"]["overall"]
        bar(a, x["rate"], i, *x["cluster95"], TEAL, text=f"{x['rate']:.0%}")
    b.set(xlim=(0.33, 1.02), xticks=np.arange(0.4, 1.01, 0.1), ylim=(-0.55, 5.9))
    b.set_yticks(range(6), [r["first"] + " vs " + r["second"] for r in pred])
    for i, (r, s) in enumerate(zip(pred, loo, strict=True)):
        x = float(r["p"])
        bar(
            b,
            x,
            i,
            float(r["lo"]),
            float(r["hi"]),
            BLUE,
            text=f"{x:.1%}",
            dark=[float(s[k]) for k in ("min_loo", "max_loo")],
        )
    save(
        fig,
        "historical",
        "Light bars show 95% bootstrap intervals across whole seeds. Heavy segments show the range after dropping each seed once.\n"
        "H and S denote Haiku and Sonnet. Forecast intervals cover sampling variation in the fitted rating model only.",
    )

    y = load()[-1]
    fig = plt.figure(figsize=(12.5, 7))
    header(
        fig,
        "Losses concentrate on shared starting positions",
        "Each column is one seed. A colored square is a loss against the script. The bar above counts all losses on that seed.",
    )
    top = fig.add_axes([0.176, 0.676, 0.79, 0.115])
    ax = fig.add_axes([0.176, 0.165, 0.79, 0.491])
    count = (1 - y).sum((1, 2))
    top.bar(
        np.arange(25),
        count,
        color=[RED if x == count.max() else BLUE for x in count],
        width=0.79,
    )
    for i, c in enumerate(count):
        if c:
            top.text(i, c + 0.2, f"{c:.0f}", ha="center", color=INK, fontsize=8)
    top.set(xlim=(-0.5, 24.5), ylim=(0, count.max() + 2), xticks=[], yticks=[])
    top.spines["bottom"].set_visible(False)
    loss = (1 - y).reshape(25, 16).T
    ax.pcolormesh(
        np.arange(26) - 0.5,
        np.arange(17) - 0.5,
        loss,
        cmap=colors.ListedColormap(["#edf2f4", RED]),
        vmin=0,
        vmax=1,
        edgecolor=WHITE,
        lw=0.9,
    )
    for k, label in enumerate(labels):
        ax.text(
            -3.1, 4 * k + 1.5, label, va="center", ha="right", weight=600, fontsize=10.5
        )
        if k:
            ax.axhline(k * 4 - 0.5, color=GRAY, lw=1.2)
    ax.set(xlim=(-0.5, 24.5), ylim=(15.5, -0.5))
    ax.set_xticks(np.arange(25), range(7, 32))
    ax.set_yticks(
        np.arange(16), ["W play", "W draw", "R play", "R draw"] * 4, fontsize=8
    )
    save(
        fig,
        "shared_losses",
        "W and R denote White and Red. Model order and roles are aligned across seeds. Pale cells are wins.",
    )


def probe():
    all_rows = csv_rows(OUT / "probe_results.csv")
    rows = {(r["model"], r["category"], r["effect"]): r for r in all_rows}
    fig = plt.figure(figsize=(12.8, 6.8))
    header(
        fig,
        "The example digit and the displayed order both change choices",
        "Paired changes in percentage points on the same two-action decisions. Positive values favor the condition named first.",
    )
    for i, (k, title, note) in enumerate(
        [
            ("example_0_1", "Example 0 vs 1", "Probability of index 0"),
            ("mapping", "Numbered 0 vs 1", "Probability of the non-pass action"),
            ("order", "Listed first vs second", "Probability of the non-pass action"),
        ]
    ):
        ax = fig.add_axes([0.162 + 0.28 * i, 0.205, 0.241, 0.465])
        ax.text(0, 1.19, title, transform=ax.transAxes, weight=650, fontsize=12)
        ax.text(0, 1.101, note, transform=ax.transAxes, fontsize=9.2, color=SUB)
        ax.set(xlim=(-71, 99), ylim=(-0.53, 5.86), xticks=[-50, 0, 50])
        ax.grid(axis="x")
        ax.axvline(0, color=GRAY, lw=1.2)
        ax.axhline(2.5, color=FAINT)
        ax.set_yticks(
            range(6),
            ["Undo", "Develop", "Q1 overall", "Undo", "Develop", "Q4 overall"]
            if not i
            else [""] * 6,
        )
        if i == 0:
            for j in (2, 5):
                ax.get_yticklabels()[j].set_weight("bold")
        for j, (m, cat) in enumerate(
            [(m, c) for m in ["Q1", "Q4"] for c in ["undo", "develop", "both"]]
        ):
            r = rows[m, cat, k]
            x = 100 * float(r["mean"])
            if abs(x) < 1e-10:
                x = 0.0
            bar(
                ax,
                x,
                j,
                100 * float(r["boot_lo"]),
                100 * float(r["boot_hi"]),
                TEAL if m == "Q4" else BLUE,
                text=f"{x:+.1f}" if x else "0.0",
            )
    save(
        fig,
        "probe",
        "64 scripted games supplied 64 develop-or-pass and 62 undo-or-finish positions. Error bars resample complete seeds.\n"
        "Each overall estimate averages available decision types within seed. These are index-only decoding trials, separate from the game evaluation.",
    )


def power():
    rows = csv_rows(OUT / "power_transfer.csv")
    cyc = csv_rows(OUT / "power_cycles.csv")
    fig = plt.figure(figsize=(12.5, 6.7))
    header(
        fig,
        "Power depends on anchor difficulty and the claim being tested",
        "Simulated four-game blocks with within-seed correlation 0.2. Each point uses 20,000 independent replications.",
    )
    for i in range(2):
        ax = fig.add_axes([0.078 + 0.49 * i, 0.31, 0.392, 0.409])
        ax.set_xscale("log", base=2)
        ax.set(
            xlim=(14, 1150),
            ylim=(-0.02, 1.03),
            yticks=[0, 0.2, 0.4, 0.6, 0.8, 1.0],
            xlabel="Independent seeds per measured pair",
        )
        ax.set_xticks(
            [16, 32, 64, 128, 256, 512, 1024], [16, 32, 64, 128, 256, 512, 1024]
        )
        pct(ax, "y")
        ax.grid(axis="y")
        ax.axhline(0.8, color=GRAY, ls="--", lw=1.3)
        if i == 0:
            ax.set_title("Detect a 20 pp scalar overprediction", loc="left")
            for a, b, c in [(0.65, 0.5, TEAL), (0.8, 0.65, BLUE), (0.96, 0.9, RED)]:
                r = [
                    x
                    for x in rows
                    if float(x["a"]) == a
                    and float(x["b"]) == b
                    and float(x["rho"]) == 0.2
                    and x["train"] == x["test"]
                    and int(x["test"]) >= 16
                    and float(x["shift"]) == -0.2
                ]
                ax.plot(
                    [int(x["test"]) for x in r],
                    [float(x["joint"]) for x in r],
                    "o-",
                    lw=2,
                    color=c,
                    ms=4.5,
                    label=f"{a:.0%} and {b:.0%} against the anchor",
                )
        else:
            ax.set_title("Certify a given three-edge cycle", loc="left")
            for p, k, c in [(0.60, 3, TEAL), (0.60, 21, BLUE), (0.55, 21, RED)]:
                r = [
                    x
                    for x in cyc
                    if float(x["rho"]) == 0.2
                    and int(x["edges"]) == k
                    and float(x["p"]) == p
                ]
                ax.plot(
                    [int(x["seeds"]) for x in r],
                    [float(x["joint"]) for x in r],
                    "o-",
                    lw=2,
                    color=c,
                    ms=4.5,
                    label=f"{p:.0%} per leg, {k} edges tested",
                )
        ax.legend(
            loc="upper left",
            bbox_to_anchor=(0, -0.29),
            borderaxespad=0,
            fontsize=9,
            handlelength=1.9,
        )
    save(
        fig,
        "power",
        "Simulations only. Left uses a joint two-sided test at .025. Right requires all three directions within a simultaneous 95% family. The dashed line marks 80% power.",
    )


if __name__ == "__main__":
    choices = {"history": history, "probe": probe, "power": power}
    parser = argparse.ArgumentParser()
    parser.add_argument("name", nargs="?", choices=list(choices))
    choice = parser.parse_args().name
    for key, f in choices.items():
        if choice is None or key == choice:
            f()
