"""Cross-play, uncertainty and checkpoint figures from derived tables only."""

import json
import math
import argparse

import numpy as np

from common import OUT, csv_rows
from figures import (
    BLUE,
    FAINT,
    GOLD,
    GRAY,
    HEAT,
    INK,
    RED,
    SUB,
    TEAL,
    WHITE,
    header,
    save,
    pct,
    plt,
    ticker,
    colors,
    bar,
)


def read(name):
    return csv_rows(OUT / (name + ".csv"))


def number(rows, field):
    return np.array([float(r[field]) for r in rows])


def short(name):
    return "Script" if name == "scripted_v1" else name


def grid(ax, value, rows, cols, *, certainty=None, copy=None, diagonal=False):
    tone = colors.Normalize(vmin=0, vmax=1)
    ax.imshow(value, norm=tone, cmap=HEAT, interpolation="nearest", aspect="auto")
    for (i, j), p in np.ndenumerate(value):
        if not np.isfinite(p):
            continue
        dark = 0.13 < p < 0.87
        ink = INK if dark else WHITE
        structural = diagonal and i == j or (copy is not None and copy[i, j])
        if structural:
            ax.add_patch(
                plt.Rectangle((j - 0.49, i - 0.49), 0.98, 0.98, fc="#eff3f6", ec="none")
            )
        ax.text(
            j,
            i,
            "—" if structural else f"{100 * p:.1f}",
            va="center",
            ha="center",
            fontsize=10,
            weight=600,
            color=GRAY if structural else ink,
        )
        if certainty is not None and certainty[i, j]:
            ax.plot(j + 0.32, i - 0.32, marker="o", color=ink, ms=3.5)
    ax.set_xticks(range(len(cols)), cols)
    ax.set_yticks(range(len(rows)), rows)
    for j in np.arange(0.5, len(cols) - 1, 1):
        ax.axvline(j, color=WHITE, lw=1.5)
    for i in np.arange(0.5, len(rows) - 1, 1):
        ax.axhline(i, color=WHITE, lw=1.5)
    ax.spines["bottom"].set_visible(False)
    ax.tick_params(labelsize=9.6)


def payoff():
    fig = plt.figure(figsize=(12.9, 6.4))
    header(
        fig,
        "How often does the row player beat the column player?",
        "Balanced score in percent. A dot marks a winning direction above 50% under simultaneous 95% intervals within that panel.",
    )
    for key, bbox, title in [
        ("local", [0.075, 0.265, 0.353, 0.425], "Local model controllers"),
        ("bot", [0.54, 0.18, 0.43, 0.54], "Heuristic policies"),
    ]:
        a = fig.add_axes(bbox)
        data = json.loads((OUT / (key + ".json")).read_text())["graph"]
        names = [short(p) for p in data["order"]]
        who = data["order"]
        mark = np.zeros((len(who), len(who)), bool)
        for r in read(key + "_payoffs"):
            i, j = who.index(r["left"]), who.index(r["right"])
            mark[i, j] = float(r["sim_lo"]) > 0.5
            mark[j, i] = float(r["sim_hi"]) < 0.5
        a.set_title(title, loc="left", pad=14)
        grid(a, np.array(data["matrix"]), names, names, certainty=mark, diagonal=True)
    save(
        fig,
        "payoffs",
        "Both panels include the script. Reversed scores are complements in the same games. Dashes mark self-comparisons. Cap forfeits count.",
    )


def transfer():
    m, b = read("local_transfer"), read("bot_transfer")
    all_rows = m + b
    labels = [r["first"] + " – " + r["second"] for r in all_rows]
    y = np.arange(len(labels), dtype=float)[::-1]
    y[: len(m)] += 1
    fig = plt.figure(figsize=(12.6, 10))
    fig.text(
        0.035, 0.955, "Prediction errors on unseen matchups", fontsize=18, weight=700
    )
    fig.text(
        0.035,
        0.91,
        "First named player’s score. Open circles show forecasts from the script. Solid dots show direct play.",
        color=SUB,
        fontsize=11,
    )
    left = fig.add_axes([0.178, 0.14, 0.322, 0.68])
    error = fig.add_axes([0.595, 0.14, 0.32, 0.68])
    for ax, title in [
        (left, "Balanced matchup score"),
        (error, "Observed minus forecast, pp"),
    ]:
        ax.set_title(title, loc="left", pad=19)
        ax.set_ylim(-0.8, y.max() + 0.8)
        ax.set_yticks(y, labels if ax == left else [""] * len(y))
        ax.axhline(len(b), color=FAINT, lw=1.8)
        ax.grid(axis="x", ls=":", lw=0.8)
        ax.tick_params(labelsize=10)
    left.set_xlim(-0.008, 1.008)
    left.set_xticks(np.arange(0, 1.01, 0.2))
    pct(left)
    left.axvline(0.5, color=GRAY, lw=1, ls="--")
    for ax, color in [(left, INK), (error, INK)]:
        ax.spines["bottom"].set_color(color)
    error.axvspan(-10, 10, fc="#edf4f7")
    error.axvline(0, lw=1.1, color=GRAY)
    lim = max(
        20,
        math.ceil(
            10
            * max(
                abs(number(all_rows, f)).max()
                for f in ["fixed_lo", "fixed_hi", "joint_lo", "joint_hi"]
            )
        )
        * 10,
    )
    error.set_xlim(-lim * 1.03, lim * 1.03)
    error.xaxis.set_major_locator(ticker.MaxNLocator(7, steps=[1, 2, 2.5, 5, 10]))
    for i, (p, r) in enumerate(zip(y, all_rows, strict=True)):
        color = BLUE if i < len(m) else TEAL
        u = float(r["forecast"])
        v = float(r["score"])
        delta = float(r["error"]) * 100
        left.plot([u, v], [p, p], lw=2, color=color, alpha=0.7)
        left.scatter(u, p, s=48, edgecolor=color, facecolor=WHITE, zorder=4)
        left.scatter(v, p, s=28, fc=color, edgecolor=WHITE, lw=0.6, zorder=5)
        for layer, lw, opacity in [("joint", 2, 0.6), ("fixed", 5, 0.82)]:
            error.plot(
                [100 * float(r[layer + k]) for k in ["_lo", "_hi"]],
                [p, p],
                color=color,
                alpha=opacity,
                lw=lw,
                solid_capstyle="round",
            )
        error.scatter(delta, p, s=30, color=INK, ec=WHITE, lw=0.65, zorder=4)
        error.text(
            1.045,
            p,
            f"{delta:+.1f}",
            transform=error.get_yaxis_transform(),
            va="center",
            color=color,
            fontsize=9.3,
            weight=600,
        )
        left.get_yticklabels()[i].set_color(color)
    fig.text(
        0.035,
        0.085,
        "Blue shows local model controllers. Green shows heuristics. Shading marks ±10 percentage points.",
        fontsize=10,
        color=SUB,
    )
    save(
        fig,
        "transfer",
        "95% seed bootstrap intervals. Thick segments condition on the forecast. Thin segments also resample calibration. Intervals are pointwise.",
    )


def calibration():
    fig = plt.figure(figsize=(12.6, 7.3))
    header(
        fig,
        "Do probabilities match observed scores?",
        "Role-specific forecasts use the opponent’s complementary deck and initiative. Dashed lines show exact calibration.",
    )
    for j, (panel, title) in enumerate(
        [("local", "Local model controllers"), ("bot", "Heuristic policies")]
    ):
        ax = fig.add_axes([0.09 + 0.49 * j, 0.22, 0.365, 0.49])
        ax.set_title(title, loc="left", pad=17)
        ax.plot([0, 1], [0, 1], ls="--", color=GRAY, lw=1.15)
        ax.set_xticks(np.linspace(0, 1, 6))
        ax.set_yticks(np.linspace(0, 1, 6))
        ax.set(xlim=(-0.02, 1.02), ylim=(-0.04, 1.04), xlabel="Mean forecast in bin")
        if j == 0:
            ax.set_ylabel("Observed score")
        ax.grid(True, ls=":", lw=0.8)
        data = read(panel + "_calibration")
        for k, name, color, marker in [
            ("star", "Marginal BT", BLUE, "o"),
            ("role_star", "Individual role profiles", TEAL, "s"),
            ("common_star", "Shared role effects", GOLD, "^"),
        ]:
            r = [x for x in data if x["model"] == k]
            x, y = number(r, "predicted"), number(r, "observed")
            # Zero-variation bins have no t interval.
            lo = number(r, "lo")
            hi = number(r, "hi")
            ax.vlines(x, lo, hi, color=color, alpha=0.75, lw=1.7)
            s = 26 + 8 * np.sqrt(number(r, "cells"))
            ax.scatter(
                x, y, s=s, ec=WHITE, lw=1, c=color, marker=marker, zorder=4, label=name
            )
    fig.legend(
        *ax.get_legend_handles_labels(),
        loc="lower center",
        bbox_to_anchor=(0.5, 0.787),
        ncol=3,
    )
    save(
        fig,
        "calibration",
        "Bins span 20 percentage points. Markers grow with the number of edge × role cells. Bars show pointwise seed t intervals where estimable.",
    )


def trajectory():
    records = read("trajectory")
    by_opp = read("checkpoint_changes")
    fig = plt.figure(figsize=(12.6, 6.7))
    header(
        fig,
        "What changed during fixed-opponent optimization?",
        "Training used only the script on 32 seeds. The final comparison uses 128 fresh seeds, matched across policies.",
    )
    ax = fig.add_axes([0.08, 0.2, 0.47, 0.51])
    right = fig.add_axes([0.70, 0.20, 0.258, 0.51])
    ax.set_title("Scores through the search", loc="left")
    right.set_title("Final minus start, pp", loc="left")
    x = np.arange(len(records))
    for prefix, label, color in [
        ("training", "Script, training", GOLD),
        ("target", "Script, fresh", BLUE),
        ("reference", "Four references, fresh", TEAL),
    ]:
        mean = number(records, prefix)
        training = prefix == "training"
        if not training:
            ax.fill_between(
                x,
                number(records, prefix + "_lo"),
                number(records, prefix + "_hi"),
                color=color,
                alpha=0.13,
                lw=0,
            )
        ax.plot(
            x,
            mean,
            "--" if training else "-",
            marker="o",
            mec=WHITE,
            mew=0.95,
            color=color,
            lw=2,
            label=label,
        )
    names = ["Start", "Keep", "Attack", "Burn", "Block", "Tricks", "Curve"]
    ax.set_xticks(x, names[: len(x)])
    ax.set_xlim(-0.2, len(records) - 0.8)
    ax.grid(axis="y")
    ax.tick_params(labelsize=9.4)
    pct(ax, "y")
    fig.legend(
        *ax.get_legend_handles_labels(),
        loc="lower left",
        bbox_to_anchor=(0.066, 0.766),
        ncol=3,
        fontsize=9.4,
    )
    right.axvline(0, color=GRAY, ls="--")
    right.grid(axis="x", ls=":")
    v = np.arange(len(by_opp))[::-1]
    for i, (y, r) in enumerate(zip(v, by_opp, strict=True)):
        value, lo, hi = [float(r[k]) * 100 for k in ("difference", "sim_lo", "sim_hi")]
        bar(right, value, y, lo, hi, TEAL if i else BLUE, text=f"{value:+.1f}")
    right.set_yticks(v, [short(r["opponent"]) for r in by_opp])
    right.set_ylim(-0.55, len(by_opp) - 0.26)
    right.margins(x=0.16)
    right.xaxis.set_major_locator(ticker.MaxNLocator(6, steps=[1, 2, 2.5, 5, 10]))
    save(
        fig,
        "optimization",
        "Bands show 95% pointwise seed bootstrap intervals. Right-hand bars use simultaneous 95% paired intervals for five opponents.",
    )


def checkpoint_games():
    rows = read("checkpoint_previous")
    ref = read("checkpoint_references")
    n = len(read("trajectory"))
    labels = ["Start", "Keep", "Attack", "Burn", "Block", "Tricks", "Curve"][:n]
    opp = list(dict.fromkeys(r["opponent"] for r in ref))
    fig = plt.figure(figsize=(12.7, 6.5))
    header(
        fig,
        "Checkpoint play on fresh deals",
        "Score for the row checkpoint, in percent. Repeated incumbents reuse the same games.",
    )
    left = fig.add_axes([0.076, 0.178, 0.38, 0.524])
    right = fig.add_axes([0.58, 0.178, 0.385, 0.524])
    table = np.array(
        [[float(r["score"]) for r in ref if int(r["step"]) == s] for s in range(n)]
    )
    triangle = np.full((n, n), np.nan)
    repeat = np.zeros((n, n), bool)
    for r in rows:
        k = (int(r["later"]), int(r["earlier"]))
        triangle[k] = float(r["score"])
        repeat[k] = int(r["structural"])
    left.set_title("Against the fixed reference policies", loc="left")
    right.set_title("Against earlier incumbents", loc="left")
    grid(left, table, labels, [short(r) for r in opp])
    grid(right, triangle[1:, :-1], labels[1:], labels[:-1], copy=repeat[1:, :-1])
    save(
        fig,
        "checkpoints",
        "Four balanced roles on each of 128 seeds per measured pairing. Dashes denote the identical policy at two different steps.",
    )


def opponent_mix():
    rows = read("opponent_mix")
    w, d, lo, hi = (number(rows, key) for key in ("weight", "gap", "low", "high"))
    a, b, k, h = (rows[0][key] for key in ("first", "second", "reference", "other"))
    crossing = -d[0] / (d[-1] - d[0])
    fig = plt.figure(figsize=(10, 5.4))
    header(
        fig,
        "The better choice depends on who will play",
        f"{a} minus {b} in percentage points. The opponent is {k} for the fraction shown and {h} for the rest.",
    )
    ax = fig.add_axes([0.095, 0.19, 0.845, 0.58])
    ax.set_xlim(-0.01, 1.01)
    ax.set_ylim(-17, 9)
    ax.set_xticks(
        [0, 0.25, 0.5, 0.75, 1], [f"Only {h}", "25%", "50%", "75%", f"Only {k}"]
    )
    ax.set_yticks([-15, -10, -5, 0, 5], ["−15", "−10", "−5", "0", "+5"])
    ax.grid(axis="y")
    ax.axhline(0, color=GRAY, lw=1.2)
    ax.fill_between(w, 100 * lo, 100 * hi, color=BLUE, alpha=0.16, lw=0)
    ax.plot(w, d * 100, color=BLUE, lw=2.6)
    ax.scatter([0, 1], 100 * d[[0, -1]], c=BLUE, s=42, zorder=4)
    ax.text(0.015, 1.8, f"{a} leads", color=SUB, weight=600)
    ax.text(0.015, -2.8, f"{b} leads", color=SUB, weight=600)
    ax.text(
        0.03, -14.6, f"{d[0] * 100:.1f} pp".replace("-", "−"), color=INK, weight=600
    )
    ax.text(1, 7.7, f"+{d[-1] * 100:.1f} pp", ha="right", color=INK, weight=600)
    ax.plot([crossing, crossing], [-17, 0], ls="--", color=GOLD, lw=1.25)
    ax.scatter([crossing], [0], s=45, c=GOLD, zorder=4)
    ax.text(
        crossing + 0.015,
        -9,
        "Estimated tie\n" + f"at {crossing:.0%} {k}",
        color=GOLD,
        weight=600,
    )
    save(
        fig,
        "opponent_mix",
        "Shading shows an approximate simultaneous 95% band from 256 paired seeds. Each seed includes both physical seats.",
    )


def targets():
    def load(name):
        return json.loads((OUT / (name + ".json")).read_text())

    forecast = load("menu_deck_forecasts")
    observed = load("menu_deck")
    script = load("aim")["script"]
    base = np.asarray(forecast["peer_baseline"])
    shift = 100 * (np.asarray(forecast["predictions"]) - base)
    fig = plt.figure(figsize=(10.9, 5.75))
    header(
        fig,
        "Changing how Q4 chose targets had opposite effects by deck",
        "Q4T minus Q4 in score points per 100 games. Each forecast starts from Q4’s measured score on that deck.",
    )
    ax = fig.add_axes([0.21, 0.19, 0.46, 0.53])
    ax.set_xlim(-25, 35)
    ax.set_ylim(-0.60, 6.6)
    ax.set_xticks(range(-20, 31, 10), ["−20", "−10", "0", "+10", "+20", "+30"])
    ax.set_yticks([])
    ax.grid(axis="x")
    ax.axvline(0, color=GRAY, lw=1.4)
    for x, title in [
        (0.027, "Opponent"),
        (0.13, "Deck"),
        (0.21, "Observed change and 95% interval"),
    ]:
        fig.text(x, 0.76, title, weight=600, fontsize=10)
    for x, text in [(0.70, "Observed"), (0.812, "One shift"), (0.925, "By deck")]:
        fig.text(x, 0.76, text, ha="center", weight=600)
    fig.text(0.867, 0.804, "Frozen forecasts", ha="center", fontsize=9, color=SUB)

    def signed(value):
        return f"{value:+.1f}".replace("-", "−")

    for j, name in enumerate(["Script", *forecast["peers"]]):
        for c, deck in enumerate(forecast["decks"]):
            y = 6 - 2.5 * j - c
            color = TEAL if c == 0 else RED
            fy = 0.19 + 0.53 * (y + 0.60) / 7.20
            if c == 0:
                fig.text(0.027, fy, name, weight=700, va="center")
                fig.text(
                    0.027,
                    fy - 0.044,
                    f"{256 if j == 0 else 80} per deck",
                    color=SUB,
                    fontsize=8.5,
                )
            fig.text(0.13, fy, deck, color=color, weight=600, va="center")
            if j == 0:
                lookup = script[deck]["score"]
                val, lo, hi = 100 * np.array([lookup["change"], *lookup["ci95"]])
            else:
                val = 100 * observed["gaps"][j - 1][c]
                lo, hi = 100 * np.array(observed["gaps95"])[:, j - 1, c]
            bar(ax, val, y, lo, hi, color)
            fig.text(
                0.70, fy, signed(val), color=color, ha="center", va="center", weight=700
            )
            for r, x in enumerate([0.812, 0.925]):
                text = "—" if j == 0 else signed(shift[r, j - 1, c])
                fig.text(x, fy, text, color=SUB, ha="center", va="center")
        if j < 2:
            ax.axhline(6 - 2.5 * j - 1.75, color=FAINT, lw=1)
    save(
        fig,
        "targets",
        "Paired seed bootstrap intervals. The script supplied the forecast shifts. Both peer forecasts were frozen before Q4T played either peer.",
    )


def player_targets():
    """Show interactions as counts at left and marginal paired contrasts at right."""
    cells = read("name_cells")
    changes = read("name_effects")
    actors = ["Q1K", "Q4"]
    (n,) = {int(r["positions"]) for r in cells}
    fig = plt.figure(figsize=(11.4, 5.85))
    header(
        fig,
        "The same damage decision with eight ways to show the players",
        f"Each model had the same {n} positions. We changed the actor’s name, the index of its own target and the line where that target appeared.",
    )
    fig.text(0.027, 0.77, "Times the model targeted itself", weight=700, fontsize=12)
    fig.text(0.522, 0.77, "Change in self-targeting frequency", weight=700, fontsize=12)
    for x, label in [
        (0.066, "Name"),
        (0.136, "Index"),
        (0.207, "Line"),
        (0.298, "Q1K"),
        (0.404, "Q4"),
    ]:
        fig.text(x, 0.699, label, ha="center", weight=600, color=SUB)
    shades = [RED, BLUE]
    for j, model in enumerate(actors):
        x = 0.298 + 0.106 * j
        model_cells = [r for r in cells if r["actor"] == model]
        assert len(model_cells) == 8
        for k, r in enumerate(model_cells):
            y = 0.65 - 0.064 * k - 0.018 * (k >= 4)
            if not j:
                for pos, label in [
                    (0.066, "AB"[int(r["name"])]),
                    (0.136, r["own_index"]),
                    (0.207, ["First", "Second"][int(r["line"])]),
                ]:
                    fig.text(pos, y, label, ha="center", va="center")
            value = int(r["self_count"]) / n
            dark = np.array(colors.to_rgb(["#781d18", "#15436c"][j]))
            color = (1 - value) * np.array([0.95, 0.96, 0.97]) + value * dark
            fig.add_artist(
                plt.Rectangle((x - 0.051, y - 0.030), 0.102, 0.060, fc=color, ec="none")
            )
            fig.text(
                x,
                y,
                r["self_count"],
                ha="center",
                va="center",
                weight=600,
                color=WHITE if value > 0.64 else INK,
            )
    ax = fig.add_axes([0.535, 0.182, 0.354, 0.49])
    ax.set_xlim(-100, 100)
    ax.set_ylim(-0.4, 5.3)
    ax.set_yticks([])
    ax.set_xticks([-100, -50, 0, 50, 100], ["−100", "−50", "0", "+50", "+100"])
    ax.axvline(0, color=GRAY, lw=1.3)
    ax.grid(axis="x")
    ax.set_xlabel("Percentage points")
    for k, (factor, label) in enumerate(
        [
            ("name", "Name A minus B"),
            ("index", "Index 0 minus 1"),
            ("line", "First line minus second"),
        ]
    ):
        y = 4.51 - 1.92 * k
        ax.text(-98, y + 0.64, label, ha="left", va="center", fontsize=10, weight=600)
        for j, model in enumerate(actors):
            (r,) = [r for r in changes if r["actor"] == model and r["factor"] == factor]
            val, lo, hi = (100 * float(r[z]) for z in ("change", "low", "high"))
            dy = y - 0.44 * j
            bar(ax, val, dy, lo, hi, shades[j])
            ax.text(
                148,
                dy,
                f"{model}  {val:+.1f}".replace("-", "−"),
                ha="right",
                va="center",
                color=shades[j],
                fontsize=9.4,
                weight=600,
            )
    save(
        fig,
        "player_targets",
        "Each effect averages over the other two factors. Lines show paired 95% bootstrap intervals, resampling shuffles within each source.",
    )


def tactic():
    """The legal list and its positions are unchanged within a deal."""
    choices = read("tactic_choices")
    actors = ("Q4", "Q1K", "Phi", "Q4T")
    cols = ("first", "second", "player", "cancel")
    fig = plt.figure(figsize=(11.6, 6.15))
    header(
        fig,
        "What changed when the other creature attacked?",
        "Each row shows 64 decisions. The dot marks the target that kept Red alive through combat when both players passed.",
    )
    fig.text(0.027, 0.71, "Controller", color=SUB, weight=600)
    fig.text(0.136, 0.71, "Attacker", color=SUB, weight=600)
    for j, (cue, title) in enumerate(
        [
            ("ordinary", "Ordinary instructions"),
            ("attacker", "Added cue to target the attacker"),
        ]
    ):
        left = 0.275 + 0.39 * j
        fig.text(left - 0.039, 0.779, title, weight=700, fontsize=12)
        for k, label in enumerate(("First", "Second", "Player", "Cancel")):
            fig.text(left + 0.087 * k, 0.71, label, ha="center", color=SUB, weight=600)
        for i, model in enumerate(actors):
            y = 0.652 - 0.142 * i
            if j == 0:
                fig.text(0.027, y - 0.029, model, va="center", weight=700, fontsize=11)
            for target in (0, 1):
                cy = y - 0.061 * target
                if not j:
                    fig.text(0.136, cy, ("First", "Second")[target], va="center")
                (r,) = [
                    a
                    for a in choices
                    if a["actor"] == model
                    and a["cue"] == cue
                    and int(a["attacker"]) == target
                ]
                values = [int(r[c]) for c in cols]
                assert sum(values) == int(r["n"]) == 64 and int(r["invalid"]) == 0
                for k, v in enumerate(values):
                    x = left + 0.087 * k
                    dark = np.array(
                        colors.to_rgb("#005b54" if k == target else "#4a5266")
                    )
                    u = v / 64
                    fg = WHITE if u > 0.63 else INK
                    fill = (1 - u) * np.array([0.945, 0.957, 0.965]) + u * dark
                    fig.add_artist(
                        plt.Rectangle(
                            (x - 0.042, cy - 0.029), 0.084, 0.058, fc=fill, ec="none"
                        )
                    )
                    fig.text(
                        x, cy, str(v), color=fg, weight=600, va="center", ha="center"
                    )
                    if k == target:
                        fig.text(
                            x - 0.027,
                            cy,
                            "●",
                            color=fg,
                            va="center",
                            ha="center",
                            fontsize=7,
                        )
    save(
        fig,
        "attacker",
        "First and second refer to the fixed menu order. Player includes either player. Cancel leaves the decision open. The cue gives no name or index.",
    )


def imitations():
    """Show how a matchup mean can hide different errors by deck."""
    rows = [
        r
        for r in read("menu_comparisons")
        if r["group"] == "pairs" and r["scenario"] != "control_loss"
    ]
    assert len(rows) == 6 and all(int(r["deals"]) == 48 for r in rows)
    fig = plt.figure(figsize=(12.6, 6.25))
    header(
        fig,
        "Matching an overall score can hide large differences by deck",
        "Both players replaced by tables of action frequencies. All gaps are the first player's model score minus its imitation score.",
    )
    for x, txt in [(0.027, "Matchup"), (0.217, "Models"), (0.298, "Tables")]:
        fig.text(
            x, 0.731, txt, ha="left" if x == 0.027 else "right", weight=700, fontsize=11
        )
    axes = [
        fig.add_axes([0.345, 0.199, 0.246, 0.482]),
        fig.add_axes([0.688, 0.199, 0.273, 0.482]),
    ]
    for ax, title in zip(axes, ("Balanced gap", "Gap by deck"), strict=True):
        ax.set_title(title, loc="left", fontsize=12, pad=23)
        ax.set_yticks([])
        ax.set_xlim(-26, 26)
        ax.set_ylim(-0.54, 5.54)
        ax.set_xticks([-20, -10, 0, 10, 20], ["−20", "−10", "0", "+10", "+20"])
        ax.axvline(0, color=GRAY, lw=1.2)
        ax.grid(axis="x", zorder=-1)
        ax.set_xlabel("Percentage points", fontsize=9.4)
    for name, c, symbol, x in [("White", BLUE, "o", 0.835), ("Red", RED, "^", 0.915)]:
        fig.add_artist(plt.Line2D([x], [0.742], marker=symbol, color=c, markersize=7))
        fig.text(x + 0.012, 0.742, name, va="center", fontsize=10, color=c, weight=600)
    for i, r in enumerate(rows):
        y = 5 - i
        fy = 0.199 + 0.482 * (y + 0.54) / 6.08
        if i % 2 == 0:
            fig.add_artist(
                plt.Rectangle(
                    (0.02, fy - 0.035), 0.286, 0.070, fc="#eef4f7", ec="none", zorder=-2
                )
            )
        m = r["left"] + " vs " + r["right"] + (" *" if int(r["unresolved"]) else "")
        fig.text(0.027, fy, m, ha="left", va="center", weight=600, fontsize=10.4)
        for x, col in [(0.217, "real"), (0.298, "control")]:
            fig.text(
                x, fy, f"{float(r[col]):.1%}", ha="right", va="center", fontsize=10.5
            )
        gap, lo, hi, w, red = [
            float(r[k]) * 100
            for k in ("difference", "t_low", "t_high", "gap_white", "gap_red")
        ]
        bar(axes[0], gap, y, lo, hi, TEAL)
        fig.text(
            0.643,
            fy,
            f"{gap:+.1f}".replace("-", "−"),
            ha="right",
            va="center",
            color=TEAL,
            weight=600,
        )
        axes[1].plot([w, red], [y + 0.116, y - 0.116], color=GRAY, alpha=0.85, lw=1.6)
        for value, offset, c, marker in [
            (w, 0.116, BLUE, "o"),
            (red, -0.116, RED, "^"),
        ]:
            axes[1].scatter(
                value,
                y + offset,
                marker=marker,
                color=c,
                s=58,
                zorder=4,
                edgecolors=WHITE,
                linewidths=0.9,
            )
    save(
        fig,
        "menu_match",
        "Balanced intervals use 48 shuffles and adjust for six comparisons. * One audit stalled after a forfeit. Deck gaps are descriptive.",
    )


def life_contrast():
    """Differentiate the specified goal from consistent play and decision changes."""
    actors = ("Q4", "Q1K", "Phi", "Q4T")
    counts = {
        (r["actor"], r["cue"]): r
        for r in read("life_counts")
        if r["subset"] == "all" and r["swap"] == "0"
    }
    changes = {
        (r["actor"], r["contrast"]): float(r["mean"]) for r in read("life_effects")
    }
    fig = plt.figure(figsize=(12.6, 6.0))
    header(
        fig,
        "One life point or the order of two options?",
        "64 paired deals per controller. The opponent and the attacker kept the same positions on the menu.",
    )
    fig.text(0.027, 0.74, "Pairs that met the short-term goal", weight=700, fontsize=12)
    fig.text(0.516, 0.74, "How often the choice changed", weight=700, fontsize=12)
    fig.text(
        0.027,
        0.68,
        "Correct target at both life totals, original order",
        color=SUB,
        fontsize=10,
    )
    fig.text(
        0.516,
        0.68,
        "Ordinary prompt, 128 comparisons per change",
        color=SUB,
        fontsize=10,
    )
    left = 0.187
    columns = (("ordinary", "Ordinary"), ("goal", "Goal"), ("rule", "Rule"))
    for j, (_, name) in enumerate(columns):
        fig.text(left + 0.113 * j, 0.585, name, ha="center", weight=600, color=SUB)
    visual = (
        ("life", "Life", TEAL, "o"),
        ("order", "Order", GOLD, "^"),
        ("repeat", "Repeat", GRAY, "s"),
    )
    for i, (_, key, c, m) in enumerate(visual):
        x = 0.533 + 0.105 * i
        fig.add_artist(plt.Line2D([x], [0.593], marker=m, color=c, markersize=7))
        fig.text(x + 0.013, 0.593, key, va="center", fontsize=10, color=INK, weight=600)
    ax = fig.add_axes([0.526, 0.182, 0.413, 0.361])
    ax.set_xlim(-0.02, 1.02)
    ax.set_ylim(-0.50, 3.50)
    ax.set_xticks([0, 0.25, 0.50, 0.75, 1])
    ax.set_yticks([])
    pct(ax)
    ax.grid(axis="x", alpha=0.32)
    for k, actor in enumerate(actors):
        cy = 0.182 + 0.361 * (3.5 - k) / 4
        fig.text(0.027, cy, actor, va="center", weight=700, fontsize=11.5)
        for j, (cue, _) in enumerate(columns):
            r = counts[actor, cue]
            value = int(r["track"])
            assert int(r["deals"]) == 64 and 0 <= value <= 64
            u = value / 64
            x = left + 0.113 * j
            fill = (1 - u) * np.array([0.945, 0.961, 0.965]) + u * np.array(
                colors.to_rgb("#005f58")
            )
            fig.add_artist(
                plt.Rectangle((x - 0.055, cy - 0.041), 0.11, 0.082, fc=fill, ec="none")
            )
            fig.text(
                x,
                cy,
                str(value),
                va="center",
                ha="center",
                weight=600,
                fontsize=11,
                color=WHITE if u > 0.62 else INK,
            )
        for j, (name, _, c, m) in enumerate(visual):
            val = changes[actor, name]
            y = 3 - k + 0.283 * (1 - j)
            ax.plot([0, val], [y, y], color=c, alpha=0.54, lw=2.7)
            ax.scatter(
                val,
                y,
                marker=m,
                color=c,
                s=48,
                zorder=3,
                edgecolor=WHITE,
                linewidth=0.75,
            )
            ax.annotate(
                f"{round(128 * val)}/128",
                (val, y),
                xytext=(8, 0),
                textcoords="offset points",
                va="center",
                color=SUB,
                fontsize=8.7,
            )
    save(
        fig,
        "life",
        "The goal gives the objective. The rule specifies when to switch. Repeat compares identical prompts with the same sampling seed.",
    )


def timing():
    """Separate matching another controller's choices from playing a game."""
    actors = ("Raid", "Q4")
    sources = {
        r["group"]: float(r["first"])
        for r in read("raid_comparisons")
        if r["group"] in actors and r["scenario"] == "low" and r["deck"] == "both"
    }
    wins = {(r["actor"], r["arm"]): r for r in read("timing_scores")}
    hit = {
        (r["actor"], int(r["flag"])): r
        for r in read("timing_agreement")
        if r["menus"] == "all"
    }
    assert len(sources) == 2 and len(wins) == 8 and len(hit) == 4
    variants = (
        ("sampled", 0, "draw", "Sample"),
        ("timed", 1, "draw", "Sample"),
        ("mode", 0, "mode", "Mode"),
        ("timed_mode", 1, "mode", "Mode"),
    )
    fig = plt.figure(figsize=(12.6, 6.85))
    header(
        fig,
        "Copying a decision and winning a game",
        "Menu imitations of Raid and Q4. Timing flags an empty stack in the player's main phase when casting is available.",
    )
    top, bottom = 0.754, 0.166
    ax1 = fig.add_axes([0.308, bottom, 0.237, top - bottom])
    ax2 = fig.add_axes([0.639, bottom, 0.248, top - bottom])
    for ax, title in (
        (ax1, "Agreement on original choices"),
        (ax2, "Score against the script"),
    ):
        ax.set_title(title, loc="left", fontsize=11.5, pad=13)
        ax.set_ylim(-0.5, 10.5)
        ax.set_yticks([])
        ax.set_xlim(-0.02, 1.02)
        ax.set_xticks([0, 0.25, 0.5, 0.75, 1])
        pct(ax)
        ax.grid(axis="x", lw=0.7)
        ax.axhline(5, color=FAINT, lw=1)
    for x, label in ((0.027, "Player"), (0.103, "Rule"), (0.214, "Timing")):
        fig.text(x, 0.78, label, weight=700, fontsize=11.5)

    def label(x, y, s, c=INK, strong=False):
        fig.text(
            x,
            bottom + (top - bottom) * (y + 0.5) / 11,
            s,
            color=c,
            va="center",
            fontsize=10,
            weight=700 if strong else 400,
        )

    def point(ax, y, c, marker, a, b):
        assert 0 <= a <= b <= 1
        ax.plot([0, a], [y, y], lw=3.4, color=c, alpha=0.45, solid_capstyle="butt")
        ax.scatter(a, y, color=c, s=47, marker=marker, zorder=3)
        value = f"{a:.1%}" if a == b else f"{a * 100:.1f}–{b:.1%}"
        label(0.557 if ax == ax1 else 0.901, y, value, c, True)

    for i, actor in enumerate(actors):
        first = 10 - 6 * i
        label(0.027, first, actor, INK, True)
        label(0.103, first, "Original", INK, True)
        point(ax2, first, INK, "D", sources[actor], sources[actor])
        for index, (arm, bit, choice, rule) in enumerate(variants):
            y = first - 1 - index
            c, marker = (TEAL, "s") if bit else (BLUE, "o")
            label(0.103, y, rule, SUB)
            label(0.214, y, "Yes" if bit else "No", c, True)
            r = wins[actor, arm]
            x = float(hit[actor, bit][choice])
            point(ax1, y, c, marker, x, x)
            point(ax2, y, c, marker, float(r["low"]), float(r["high"]))
    save(
        fig,
        "timing",
        "Agreement is expected per decision. Scores use 128 shared shuffles. Ranges allow either winner in unresolved games. Dots show the lower end.",
    )


PLOTS = {
    "targets": targets,
    "opponent_mix": opponent_mix,
    "payoffs": payoff,
    "transfer": transfer,
    "calibration": calibration,
    "optimization": trajectory,
    "checkpoints": checkpoint_games,
}
if (OUT / "name_cells.csv").exists():
    PLOTS["player_targets"] = player_targets
if (OUT / "tactic_choices.csv").exists():
    PLOTS["attacker"] = tactic
if (OUT / "menu_comparisons.csv").exists():
    PLOTS["menu_match"] = imitations
if (OUT / "life_effects.csv").exists():
    PLOTS["life"] = life_contrast
if (OUT / "timing_scores.csv").exists():
    PLOTS["timing"] = timing


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("names", nargs="*")
    for name in parser.parse_args().names or PLOTS:
        PLOTS[name]()
