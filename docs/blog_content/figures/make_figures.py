"""Generate the blog figures.

Run from the repo root:
    uv run --with matplotlib python docs/blog_content/figures/make_figures.py

Outputs (next to this script):
    fig1_loop.png        generation and evaluation loop
    fig2_dials.png       the seven dials as a mixing board
    fig3_tension.png     illustrative fidelity / privacy / utility tension
    fig4_same_loop.png   same loop, four settings

Also writes:
    ../qa_alignment_pipeline/images/SLM_finetuning_flowchart.png
"""

from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from matplotlib.patches import FancyArrowPatch, FancyBboxPatch

OUT = Path(__file__).resolve().parent

INK = "#1f2933"
MUTED = "#6b7785"
BLUE = "#2f6fdb"
TEAL = "#1a9e8f"
ORANGE = "#e8833a"
PURPLE = "#7a5cc7"
RED = "#d64545"
GOLD = "#d9a21b"
PALE = {
    BLUE: "#e6eefb",
    TEAL: "#e0f4f1",
    ORANGE: "#fcefe3",
    PURPLE: "#eee9f9",
    RED: "#fbe7e7",
    GOLD: "#fbf2d9",
}

plt.rcParams["font.family"] = "DejaVu Sans"


def box(ax, x, y, w, h, text, color, sub=None, fs=11, sub_fs=8.5):
    patch = FancyBboxPatch(
        (x, y),
        w,
        h,
        boxstyle="round,pad=0.02,rounding_size=0.12",
        linewidth=1.8,
        edgecolor=color,
        facecolor=PALE[color],
    )
    ax.add_patch(patch)
    if sub:
        ax.text(x + w / 2, y + h * 0.64, text, ha="center", va="center", fontsize=fs, fontweight="bold", color=INK)
        ax.text(x + w / 2, y + h * 0.28, sub, ha="center", va="center", fontsize=sub_fs, color=MUTED)
    else:
        ax.text(x + w / 2, y + h / 2, text, ha="center", va="center", fontsize=fs, fontweight="bold", color=INK)


def arrow(ax, p0, p1, color=MUTED, rad=0.0, lw=1.8, style="-|>", ls="-"):
    ax.add_patch(
        FancyArrowPatch(
            p0,
            p1,
            arrowstyle=style,
            mutation_scale=16,
            linewidth=lw,
            color=color,
            connectionstyle=f"arc3,rad={rad}",
            linestyle=ls,
        )
    )


def fig_loop():
    fig, ax = plt.subplots(figsize=(11, 4.6))
    ax.set_xlim(0, 11)
    ax.set_ylim(0, 4.6)
    ax.axis("off")

    steps = [
        ("1  Define", "task, metric,\nseed data", BLUE),
        ("2  Generate", "method + models", TEAL),
        ("3  Filter", "rules, checks,\njudges", GOLD),
        ("4  Evaluate", "the dials that\nmatter", PURPLE),
        ("5  Scale", "only when\nevaluation is good", ORANGE),
    ]
    w, h, gap = 1.75, 1.5, 0.4
    x0, y = 0.25, 1.9
    xs = []
    for i, (t, s, c) in enumerate(steps):
        x = x0 + i * (w + gap)
        xs.append(x)
        box(ax, x, y, w, h, t, c, sub=s)
        if i:
            arrow(ax, (xs[i - 1] + w + 0.03, y + h / 2), (x - 0.03, y + h / 2))

    # feedback arrow: evaluate -> generate
    arrow(
        ax,
        (xs[3] + w / 2, y - 0.05),
        (xs[1] + w / 2, y - 0.05),
        color=RED,
        rad=-0.45,
        lw=2.2,
    )
    ax.text(
        (xs[1] + xs[3] + w) / 2,
        0.65,
        "evaluation results feed back into generation",
        ha="center",
        fontsize=10.5,
        color=RED,
        style="italic",
    )

    ax.text(
        5.5,
        4.15,
        "Generation is one step of five",
        ha="center",
        fontsize=15,
        fontweight="bold",
        color=INK,
    )
    ax.text(
        5.5,
        3.72,
        "Design the evaluation before you generate at volume",
        ha="center",
        fontsize=10.5,
        color=MUTED,
    )
    fig.savefig(OUT / "fig1_loop.png", dpi=180, bbox_inches="tight", facecolor="white")
    plt.close(fig)


def fig_dials():
    dials = [
        ("Fidelity", "Does it match the\nreal distribution?", 0.72, BLUE),
        ("Quality", "Is this instance\nvalid and correct?", 0.85, TEAL),
        ("Utility", "Does it help the\ndownstream task?", 0.66, ORANGE),
        ("Diversity", "New situations, or\nclones of the seed?", 0.50, PURPLE),
        ("Coverage", "Did we reach the\ntail we are missing?", 0.40, GOLD),
        ("Privacy", "Too close to a real\nperson or record?", 0.78, RED),
        ("Efficiency", "Cost per\nuseful sample", 0.58, INK),
    ]

    fig, ax = plt.subplots(figsize=(11, 5.4))
    ax.set_xlim(0, 11)
    ax.set_ylim(0, 5.4)
    ax.axis("off")
    ax.text(5.5, 5.0, "The seven dials", ha="center", fontsize=15, fontweight="bold", color=INK)
    ax.text(
        5.5,
        4.62,
        "You can not max them all. Pick the ones your task needs.",
        ha="center",
        fontsize=10.5,
        color=MUTED,
    )

    n = len(dials)
    left, right = 0.6, 10.4
    step = (right - left) / (n - 1)
    track_y0, track_y1 = 1.9, 4.0
    for i, (name, q, val, c) in enumerate(dials):
        x = left + i * step
        ax.add_patch(
            FancyBboxPatch(
                (x - 0.06, track_y0),
                0.12,
                track_y1 - track_y0,
                boxstyle="round,pad=0,rounding_size=0.06",
                facecolor="#e1e5ea",
                edgecolor="none",
            )
        )
        ky = track_y0 + val * (track_y1 - track_y0)
        ax.add_patch(
            FancyBboxPatch(
                (x - 0.06, track_y0),
                0.12,
                ky - track_y0,
                boxstyle="round,pad=0,rounding_size=0.06",
                facecolor=c,
                edgecolor="none",
                alpha=0.55,
            )
        )
        ax.add_patch(
            FancyBboxPatch(
                (x - 0.27, ky - 0.1),
                0.54,
                0.2,
                boxstyle="round,pad=0.01,rounding_size=0.08",
                facecolor="white",
                edgecolor=c,
                linewidth=2.2,
                zorder=5,
            )
        )
        ax.text(x, 1.45, name, ha="center", va="center", fontsize=10.5, fontweight="bold", color=INK)
        ax.text(x, 0.8, q, ha="center", va="center", fontsize=7.6, color=MUTED)

    fig.savefig(OUT / "fig2_dials.png", dpi=180, bbox_inches="tight", facecolor="white")
    plt.close(fig)


def fig_tension():
    """Illustrative (not measured) curves.

    Utility saturates as distributional fidelity rises. Privacy risk climbs
    earlier than exact copies: outliers and preserved correlations leak first.
    """
    x = np.linspace(0, 1, 200)
    utility = 1 - np.exp(-4.2 * x)
    utility = utility / utility.max()
    # Rises through the middle of the axis, then steepens. Exact copies are
    # the right-hand end, not the point where risk begins.
    privacy_risk = 0.03 + 0.97 * x**1.7

    fig, ax = plt.subplots(figsize=(8.6, 5.2))
    ax.plot(x, utility, color=ORANGE, lw=3, label="Utility (downstream usefulness)")
    ax.plot(x, privacy_risk, color=RED, lw=3, label="Privacy risk (leakage about real people)")

    sweet = 0.52
    ax.axvspan(sweet - 0.10, sweet + 0.10, color=TEAL, alpha=0.14)
    ax.text(
        sweet,
        1.06,
        "a compromise",
        ha="center",
        color=TEAL,
        fontsize=10.5,
        fontweight="bold",
    )
    ax.annotate(
        "diminishing returns:\nutility flattens",
        xy=(0.78, utility[int(0.78 * 199)] - 0.02),
        xytext=(0.22, 0.32),
        fontsize=9.5,
        color=INK,
        arrowprops=dict(arrowstyle="->", color=MUTED),
    )
    ax.annotate(
        "outliers and correlations\nleak before exact copies",
        xy=(0.58, privacy_risk[int(0.58 * 199)]),
        xytext=(0.62, 0.28),
        fontsize=9.5,
        color=INK,
        arrowprops=dict(arrowstyle="->", color=MUTED),
    )

    ax.set_xlim(0, 1)
    ax.set_ylim(0, 1.18)
    ax.set_xticks([0, 1])
    ax.set_xticklabels(["weak match", "close match"], fontsize=10, color=MUTED)
    ax.set_yticks([])
    ax.set_xlabel("Fidelity (how closely the synthetic distribution matches the real one)", fontsize=11, color=INK)
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)
    for s in ("left", "bottom"):
        ax.spines[s].set_color("#c5ccd3")
    ax.legend(loc="upper left", frameon=False, fontsize=10, bbox_to_anchor=(0.0, 0.93))
    ax.set_title("You can't max all the dials", fontsize=14, fontweight="bold", color=INK, pad=22)
    fig.text(
        0.5,
        -0.04,
        "Conceptual illustration, not measured data.",
        ha="center",
        fontsize=8.5,
        color=MUTED,
        style="italic",
    )
    fig.savefig(OUT / "fig3_tension.png", dpi=180, bbox_inches="tight", facecolor="white")
    plt.close(fig)


def fig_same_loop():
    fig, ax = plt.subplots(figsize=(11.5, 9.3))
    ax.set_xlim(0, 11.5)
    ax.set_ylim(-0.2, 9.1)
    ax.axis("off")
    ax.text(5.75, 8.85, "Same loop, different dials", ha="center", fontsize=15, fontweight="bold", color=INK)

    stages = ["Define", "Generate", "Filter", "Evaluate", "Scale"]
    colors = [BLUE, TEAL, GOLD, PURPLE, ORANGE]
    rows = [
        (
            "Agent benchmark",
            "dials: diversity, fidelity, quality",
            6.3,
            [
                "benchmark agents\noffline; no task data",
                "personas + task types\n+ real DB rows -> LLM",
                "policy rules,\ntask-type rules, replay",
                "outcome scoring:\nDB state + replies",
                "SaaS billing\ndomain",
            ],
        ),
        (
            "Tabular synthesis",
            "dials: utility, fidelity, privacy",
            4.2,
            [
                "share + augment;\nfull private dataset",
                "TabDDPM, ClavaDDPM\ntrained on real data",
                "range and type\nchecks",
                "fidelity, TSTR utility,\nprivacy attacks",
                "release to\ncollaborators",
            ],
        ),
        (
            "Rare-case images",
            "dials: coverage, fidelity, quality",
            2.1,
            [
                "detector for rare\nroadside objects",
                "FLUX.2 Klein edits\nreal street scenes",
                "VLM judge, CLIP,\nbox + placement gates",
                "detector trained on\nreal vs real + synth",
                "100 accepted\nimages per class",
            ],
        ),
        (
            "QA for a small model",
            "dials: quality, coverage, utility",
            0.0,
            [
                "frozen test set\nfirst; baseline",
                "teacher writes QA\nfrom each passage",
                "heuristics, then\nLLM judge",
                "same test set,\nscored by failure mode",
                "LoRA SFT + DPO;\ngrow test sets next",
            ],
        ),
    ]
    w, h, gap = 1.7, 1.35, 0.3
    x0 = 0.35
    for title, dials, y, texts in rows:
        ax.text(x0, y + h + 0.4, title, fontsize=12.5, fontweight="bold", color=INK, va="center")
        ax.text(x0 + 3.0, y + h + 0.4, dials, fontsize=10, color=RED, va="center", style="italic")
        for i, (st, c, t) in enumerate(zip(stages, colors, texts)):
            x = x0 + i * (w + gap)
            box(ax, x, y, w, h, st, c, sub=t, fs=10.5, sub_fs=7.8)
            if i:
                arrow(ax, (x - gap + 0.02, y + h / 2), (x - 0.02, y + h / 2), lw=1.5)
    fig.savefig(OUT / "fig4_same_loop.png", dpi=180, bbox_inches="tight", facecolor="white")
    plt.close(fig)


def fig_slm_loop():
    """Data loop for specializing a small model. Two rows, same box style as fig1."""
    fig, ax = plt.subplots(figsize=(11.4, 5.9))
    ax.set_xlim(0, 11.4)
    ax.set_ylim(0, 5.9)
    ax.axis("off")

    ax.text(
        5.7,
        5.52,
        "The data loop for a small model",
        ha="center",
        fontsize=15,
        fontweight="bold",
        color=INK,
    )
    ax.text(
        5.7,
        5.1,
        "Build the test before the data, then score the same test again",
        ha="center",
        fontsize=10.5,
        color=MUTED,
    )

    w, h, gap = 2.35, 1.48, 0.34
    x0 = 0.28
    y_top, y_bot = 3.15, 0.32
    rows = [
        (
            y_top,
            [
                ("1  Pick domain", "scope and\ngoals", BLUE),
                ("2  Build test set", "held-out\nquestions", BLUE),
                ("3  Run baseline", "answers before\ntraining", PURPLE),
                ("4  Judge scores", "grade answer\nquality", GOLD),
            ],
        ),
        (
            y_bot,
            [
                ("5  Generate data", "training pairs\nfrom passages", TEAL),
                ("6  Fine-tune", "update the\nstudent", ORANGE),
                ("7  Re-run test", "the same\nquestions", PURPLE),
                ("8  Compare scores", "measure the\ngain", GOLD),
            ],
        ),
    ]
    for y, steps in rows:
        xs = []
        for i, (title, sub, color) in enumerate(steps):
            x = x0 + i * (w + gap)
            xs.append(x)
            box(ax, x, y, w, h, title, color, sub=sub)
            if i:
                arrow(ax, (xs[i - 1] + w + 0.03, y + h / 2), (x - 0.03, y + h / 2))

    # Step 4 continues into step 5: out the right side, across the gutter, down.
    x_right = x0 + 3 * (w + gap) + w
    x_into = x0 + w / 2
    y_exit = y_top + h / 2
    y_gutter = (y_top + y_bot + h) / 2
    x_out = x_right + 0.26
    ax.plot(
        [x_right + 0.04, x_out, x_out, x_into, x_into],
        [y_exit, y_exit, y_gutter, y_gutter, y_gutter],
        color=MUTED,
        lw=1.8,
        solid_capstyle="round",
        solid_joinstyle="round",
    )
    arrow(ax, (x_into, y_gutter), (x_into, y_bot + h + 0.05))

    out = (
        Path(__file__).resolve().parents[1]
        / "qa_alignment_pipeline"
        / "images"
        / "SLM_finetuning_flowchart.png"
    )
    fig.savefig(out, dpi=180, bbox_inches="tight", facecolor="white")
    plt.close(fig)


if __name__ == "__main__":
    fig_loop()
    fig_dials()
    fig_tension()
    fig_same_loop()
    fig_slm_loop()
    print("done")
