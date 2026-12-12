"""Create report and slide figures from metrics.json (no numbers are typed in here)."""
from __future__ import annotations

import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib import font_manager

import preprocessing as pp

ROOT = Path(__file__).resolve().parent
FIG_DIR = ROOT / "figures"

# Palette (validated for colour-vision deficiency, 3:1 contrast on white)
DIABETES = "#2E5C9A"
KIDNEY = "#159A9C"
INK = "#14263F"
MUTED = "#5B6B80"
GRID = "#E3E8EF"
NEUTRAL = "#C9D3DF"

FONT = "Inter" if any("Inter" in f.name for f in font_manager.fontManager.ttflist) else "DejaVu Sans"
plt.rcParams.update({
    "font.family": FONT,
    "font.size": 10,
    "text.color": INK,
    "axes.labelcolor": MUTED,
    "axes.edgecolor": NEUTRAL,
    "axes.titlesize": 11.5,
    "axes.titleweight": "semibold",
    "axes.titlecolor": INK,
    "axes.titlelocation": "left",
    "axes.titlepad": 10,
    "xtick.color": MUTED,
    "ytick.color": MUTED,
    "axes.spines.top": False,
    "axes.spines.right": False,
    "savefig.dpi": 220,
    "savefig.bbox": "tight",
    "savefig.facecolor": "white",
})

METRIC_LABELS = [("accuracy", "Accuracy"), ("precision", "Precision"), ("recall", "Recall"),
                 ("f1", "F1-score"), ("roc_auc", "ROC AUC")]


def load() -> dict:
    return json.loads((ROOT / "metrics.json").read_text())


def comparison_bar(m: dict) -> None:
    fig, ax = plt.subplots(figsize=(8.2, 3.9))
    keys = [k for k, _ in METRIC_LABELS]
    x = range(len(keys))
    w = 0.36
    for offset, (key, color, label) in zip(
            (-w / 2 - 0.01, w / 2 + 0.01),
            [("diabetes", DIABETES, "Diabetes · Logistic Regression"),
             ("kidney", KIDNEY, "Kidney disease · Decision Tree")]):
        vals = [m[key]["metrics"][k] for k in keys]
        bars = ax.bar([i + offset for i in x], vals, width=w, color=color, label=label,
                      edgecolor="white", linewidth=1.5)
        for b, v in zip(bars, vals):
            ax.text(b.get_x() + b.get_width() / 2, v + 0.006, f"{v:.3f}", ha="center",
                    va="bottom", fontsize=8.5, color=INK)
    ax.set_xticks(list(x), [lbl for _, lbl in METRIC_LABELS])
    ax.set_ylim(0.80, 1.02)
    ax.set_ylabel("Score on held-out test set")
    ax.yaxis.grid(True, color=GRID, linewidth=0.8)
    ax.set_axisbelow(True)
    ax.tick_params(axis="x", length=0, labelsize=10, labelcolor=INK)
    ax.legend(loc="upper left", bbox_to_anchor=(0, 1.16), ncol=2, frameon=False, fontsize=9.5)
    ax.text(1.0, -0.17, "y-axis starts at 0.80 to show differences; each model is scored on its own test set.",
            transform=ax.transAxes, ha="right", fontsize=8, color=MUTED)
    fig.savefig(FIG_DIR / "comparison_bar.png")
    plt.close(fig)


def confusion_matrices(m: dict) -> None:
    fig, axes = plt.subplots(1, 2, figsize=(8.2, 3.5))
    specs = [("diabetes", DIABETES, ["Negative", "Positive"], "Diabetes (n = {n})"),
             ("kidney", KIDNEY, ["Not CKD", "CKD"], "Kidney disease (n = {n})")]
    from matplotlib.colors import LinearSegmentedColormap
    for ax, (key, color, labels, title) in zip(axes, specs):
        cm = m[key]["metrics"]["confusion_matrix"]
        grid = [[cm["tn"], cm["fp"]], [cm["fn"], cm["tp"]]]
        cmap = LinearSegmentedColormap.from_list(key, ["#F4F7FA", color])
        ax.imshow(grid, cmap=cmap, vmin=0, vmax=max(max(r) for r in grid))
        names = [["TN", "FP"], ["FN", "TP"]]
        for i in range(2):
            for j in range(2):
                v = grid[i][j]
                dark = v > 0.55 * max(max(r) for r in grid)
                ax.text(j, i - 0.08, str(v), ha="center", va="center", fontsize=18,
                        fontweight="semibold", color="white" if dark else INK)
                ax.text(j, i + 0.25, names[i][j], ha="center", va="center", fontsize=8.5,
                        color="white" if dark else MUTED)
        ax.set_xticks([0, 1], labels)
        ax.set_yticks([0, 1], labels)
        ax.set_xlabel("Predicted")
        ax.set_ylabel("Actual")
        ax.set_title(title.format(n=m[key]["metrics"]["n_test"]))
        for s in ax.spines.values():
            s.set_visible(False)
        ax.tick_params(length=0)
    fig.tight_layout(w_pad=3)
    fig.savefig(FIG_DIR / "confusion_matrices.png")
    plt.close(fig)


def roc_curves(m: dict) -> None:
    fig, axes = plt.subplots(1, 2, figsize=(8.2, 3.6), sharey=True)
    for ax, (key, color, title) in zip(axes, [("diabetes", DIABETES, "Diabetes · Logistic Regression"),
                                              ("kidney", KIDNEY, "Kidney disease · Decision Tree")]):
        r = m[key]["metrics"]["roc_curve"]
        auc = m[key]["metrics"]["roc_auc"]
        ax.plot([0, 1], [0, 1], color=NEUTRAL, linestyle="--", linewidth=1)
        ax.plot(r["fpr"], r["tpr"], color=color, linewidth=2, drawstyle="default")
        ax.fill_between(r["fpr"], r["tpr"], color=color, alpha=0.08)
        ax.text(0.97, 0.06, f"AUC = {auc:.3f}", transform=ax.transAxes, ha="right",
                fontsize=10.5, fontweight="semibold", color=INK)
        ax.set_title(title)
        ax.set_xlabel("False positive rate")
        ax.set_xlim(-0.01, 1.01)
        ax.set_ylim(0, 1.02)
        ax.grid(True, color=GRID, linewidth=0.8)
        ax.set_axisbelow(True)
    axes[0].set_ylabel("True positive rate")
    fig.tight_layout(w_pad=2)
    fig.savefig(FIG_DIR / "roc_curves.png")
    plt.close(fig)


def pretty_feature(name: str) -> str:
    base, _, level = name.rpartition("_")
    if base in pp.FEATURE_LABELS:
        short = pp.FEATURE_LABELS[base].split(" (")[0]
        return f"{short} = {level}"
    return pp.FEATURE_LABELS.get(name, name).split(" (")[0]


def importance(m: dict) -> None:
    fig, axes = plt.subplots(1, 2, figsize=(8.6, 3.9), gridspec_kw={"width_ratios": [1.15, 1]})
    # Logistic regression coefficients (top 10 by magnitude)
    items = m["diabetes"]["importance"]["items"][:10][::-1]
    ax = axes[0]
    vals = [d["value"] for d in items]
    ax.barh([pretty_feature(d["feature"]) for d in items], vals,
            color=[DIABETES if v > 0 else "#9DB3D3" for v in vals], height=0.62)
    ax.axvline(0, color=NEUTRAL, linewidth=1)
    ax.set_title("Diabetes: largest coefficients")
    ax.set_xlabel("Coefficient (log-odds; + favours Positive)")
    ax.xaxis.grid(True, color=GRID, linewidth=0.8)
    ax.set_axisbelow(True)
    ax.tick_params(axis="y", length=0, labelsize=8.8, labelcolor=INK)
    # Decision tree importances (all non-zero)
    items = m["kidney"]["importance"]["items"][::-1]
    ax = axes[1]
    vals = [d["value"] for d in items]
    bars = ax.barh([pretty_feature(d["feature"]) for d in items], vals, color=KIDNEY, height=0.62)
    for b, v in zip(bars, vals):
        ax.text(v + 0.01, b.get_y() + b.get_height() / 2, (f"{v:.2f}" if v >= 0.01 else f"{v:.3f}"), va="center", fontsize=8.5, color=INK)
    ax.set_title("Kidney: decision tree importance")
    ax.set_xlabel("Gini importance (sums to 1)")
    ax.set_xlim(0, max(vals) * 1.18)
    ax.xaxis.grid(True, color=GRID, linewidth=0.8)
    ax.set_axisbelow(True)
    ax.tick_params(axis="y", length=0, labelsize=8.8, labelcolor=INK)
    fig.tight_layout(w_pad=2.5)
    fig.savefig(FIG_DIR / "feature_importance.png")
    plt.close(fig)


def class_balance(m: dict) -> None:
    fig, axes = plt.subplots(1, 2, figsize=(8.2, 2.5), sharex=False)
    d = m["diabetes"]["dataset"]
    k = m["kidney"]["dataset"]
    rows = [
        (axes[0], "Diabetes", DIABETES, [
            (f"Raw ({d['raw_rows']} rows)", d["class_counts_raw"]["Positive"], d["class_counts_raw"]["Negative"]),
            (f"Unique rows ({d['rows_after_dedup']})",
             d["class_counts_clean"]["Positive"], d["class_counts_clean"]["Negative"])],
         ("Positive", "Negative")),
        (axes[1], "Kidney disease", KIDNEY, [
            (f"Labels cleaned ({k['rows_after_dedup']} rows)",
             k["class_counts_raw"]["ckd"], k["class_counts_raw"]["notckd"])],
         ("CKD", "Not CKD")),
    ]
    xmax = max(d["raw_rows"], k["rows_after_dedup"])
    for ax, title, color, data, (pos_name, neg_name) in rows:
        for i, (label, pos, neg) in enumerate(data):
            ax.barh(i, pos, color=color, height=0.52, edgecolor="white", linewidth=1.5)
            ax.barh(i, neg, left=pos, color=NEUTRAL, height=0.52, edgecolor="white", linewidth=1.5)
            ax.text(pos / 2, i, str(pos), ha="center", va="center", color="white", fontsize=9,
                    fontweight="semibold")
            ax.text(pos + neg / 2, i, str(neg), ha="center", va="center", color=INK, fontsize=9)
            ax.text(pos + neg + xmax * 0.02, i, f"{pos / (pos + neg):.0%} {pos_name.lower() if pos_name != 'CKD' else 'CKD'}",
                    ha="left", va="center", color=MUTED, fontsize=8.5)
        ax.set_yticks(range(len(data)), [r[0] for r in data], fontsize=8.8, color=INK)
        ax.set_xlim(0, xmax * 1.28)
        ax.set_ylim(1.5, -0.9)
        ax.set_title(title)
        ax.tick_params(length=0)
        ax.set_xticks([])
        ax.spines["bottom"].set_visible(False)
        ax.spines["left"].set_visible(False)
        from matplotlib.patches import Patch
        ax.legend(handles=[Patch(color=color, label=pos_name), Patch(color=NEUTRAL, label=neg_name)],
                  loc="upper left", bbox_to_anchor=(0, 1.02), ncol=2, frameon=False, fontsize=8.5,
                  handlelength=1, handleheight=1)
    fig.tight_layout(w_pad=3)
    fig.savefig(FIG_DIR / "class_balance.png")
    plt.close(fig)


def main() -> None:
    FIG_DIR.mkdir(exist_ok=True)
    m = load()
    comparison_bar(m)
    confusion_matrices(m)
    roc_curves(m)
    importance(m)
    class_balance(m)
    print("figures written:", sorted(p.name for p in FIG_DIR.glob("*.png")))


if __name__ == "__main__":
    main()


def screenshot_crops() -> None:
    """Crop the real app screenshots (taken at 2x) for the report and slides."""
    from PIL import Image
    shots = ROOT / "screenshots"
    crops = {
        "app_diabetes.png": ("02_diabetes_positive.png", (0, 0, 2880, 1560)),
        "app_kidney.png": ("05_kidney_ckd.png", (720, 120, 2760, 1300)),
        "app_comparison.png": ("07b_evaluation_full.png", (700, 2500, 2880, 3420)),
        "app_evaluation.png": ("07b_evaluation_full.png", (700, 120, 2760, 1420)),
    }
    for name, (src, box) in crops.items():
        path = shots / src
        if path.exists():
            Image.open(path).crop(box).save(FIG_DIR / name, optimize=True)


if __name__ == "__main__":
    screenshot_crops()
