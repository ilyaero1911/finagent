"""Generate the README figure from the saved market experiment."""

import json
from pathlib import Path
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

folds = json.loads(Path("reports/risk.json").read_text())["folds"]
fig, (ax, delta) = plt.subplots(
    1, 2, figsize=(12, 4), gridspec_kw={"width_ratios": [1.4, 1]}, layout="constrained"
)
x = np.arange(3)
labels = ["H1 2025", "H2 2025", "Jan–Sep 2026"]
for i, (k, name, c) in enumerate(
    [
        ("vol20", "20d volatility", "#94a3b8"),
        ("logit", "Logistic", "#43566e"),
        ("lightgbm", "LightGBM", "#119e89"),
        ("catboost", "CatBoost", "#206bc4"),
    ]
):
    ax.bar(
        x + (i - 1.5) * 0.19,
        [f["models"][k]["ap"] for f in folds],
        width=0.175,
        label=name,
        color=c,
    )
ax.set_xticks(x, labels)
ax.set_ylim(0, 0.35)
ax.legend(frameon=False, ncol=4, fontsize=8, loc="upper left")
ax.set_title("Average precision by test window", loc="left", pad=14, weight="bold")
for i, f in enumerate(folds):
    p = f["models"]["catboost"]["ap"] - f["models"]["vol20"]["ap"]
    lo, hi = f["cat_vs_vol20"]["delta_ap_95"]
    delta.plot([i, i], [lo, hi], color="#206bc4", lw=2.5)
    delta.scatter([i], [p], color="#206bc4", s=64, zorder=3)
    delta.annotate(
        f"{p:+.3f}",
        (i, p),
        xytext=(8, 0),
        textcoords="offset points",
        va="center",
        fontsize=9,
    )
delta.set_xticks(x, labels)
delta.set_xlim(-0.4, 2.55)
delta.axhline(0, color="#43566e", ls="--", lw=1)
delta.set_title(
    "CatBoost − volatility · 95% block intervals", loc="left", pad=14, weight="bold"
)
for panel in (ax, delta):
    panel.spines[:].set_visible(False)
    panel.tick_params(length=0, pad=7, colors="#43566e", labelsize=9)
    panel.grid(axis="y", color="#e1e9f1")
    panel.set_axisbelow(True)
fig.savefig("docs/market.png", dpi=150)
