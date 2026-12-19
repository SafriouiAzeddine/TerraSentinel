"""Regenerate the EDA / ML figures used in README.md from files already in the repo.

Run from the repository root:
    python docs/generate_figures.py

Inputs : data_samples/summary.json, apps/ml_engine/models/*/metadata.json
Outputs: docs/images/eda_*.png, docs/images/ml_*.png
Needs  : matplotlib, numpy  (pip install matplotlib numpy)
"""
import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "docs" / "images"
OUT.mkdir(parents=True, exist_ok=True)

GREEN, NAVY, AMBER, RED, LIGHT, GREY = "#174D36", "#1F3A5F", "#E0A030", "#C0392B", "#8FB8A0", "#7A8C84"
plt.rcParams.update({"axes.spines.top": False, "axes.spines.right": False,
                     "axes.titleweight": "bold", "axes.titlesize": 12, "figure.dpi": 150})

data = json.load(open(ROOT / "data_samples" / "summary.json"))["categories"]
NAMES = {"snowfall": "Heavy Snowfall", "storms": "Storms", "drought": "Drought",
         "floods": "Floods", "heatwaves": "Heatwaves", "precipitation": "Extreme Precip."}
ORDER = ["storms", "snowfall", "drought", "heatwaves", "precipitation", "floods"]


def meta(cat):
    return json.load(open(ROOT / "apps" / "ml_engine" / "models" / cat / "metadata.json"))


# 1. Dataset overview ---------------------------------------------------------
fig, ax = plt.subplots(1, 2, figsize=(12, 4.4))
rec = [data[c]["total_records"] for c in ORDER]
bars = ax[0].barh([NAMES[c] for c in ORDER], rec, color=GREEN); ax[0].invert_yaxis()
for r, v in zip(bars, rec):
    ax[0].text(v + 15000, r.get_y() + r.get_height() / 2, f"{v:,}", va="center", fontsize=9)
ax[0].set_title("Cleaned records per hazard category"); ax[0].set_xlim(0, max(rec) * 1.22); ax[0].set_xlabel("records")
pct = [data[c]["kpis"]["high_risk_pct"] for c in ORDER]
bars = ax[1].barh([NAMES[c] for c in ORDER], pct, color=[AMBER if p < 15 else RED for p in pct]); ax[1].invert_yaxis()
for r, v in zip(bars, pct):
    ax[1].text(v + 0.8, r.get_y() + r.get_height() / 2, f"{v:.2f}%", va="center", fontsize=9)
ax[1].set_title("High-risk share of records (class balance)"); ax[1].set_xlim(0, max(pct) * 1.2)
ax[1].set_xlabel("% labelled high-risk"); ax[1].set_yticklabels([])
fig.tight_layout(); fig.savefig(OUT / "eda_dataset_overview.png"); plt.close(fig)

# 2. Snowfall trends ------------------------------------------------------------
snow = data["snowfall"]
fig, ax = plt.subplots(1, 2, figsize=(12, 4.2), gridspec_kw={"width_ratios": [1.5, 1]})
years = [r["year"] for r in snow["yearly_trend"]]; vals = [r["high_risk_events"] for r in snow["yearly_trend"]]
ax[0].fill_between(years, vals, color=LIGHT, alpha=.6); ax[0].plot(years, vals, color=GREEN, lw=2, marker="o", ms=3)
ax[0].set_title("Heavy-snow days per year, all 51 stations"); ax[0].set_ylabel("high-risk days"); ax[0].set_xlabel("year")
months = list("JFMAMJJASOND"); mvals = [r["high_risk_events"] for r in snow["monthly_trend"]]
ax[1].bar(months, mvals, color=[NAVY if v > 400 else GREY for v in mvals])
ax[1].set_title("Seasonality: heavy-snow days by month"); ax[1].set_xlabel("month")
fig.tight_layout(); fig.savefig(OUT / "eda_snowfall_trends.png"); plt.close(fig)

# 3. Top states ---------------------------------------------------------------
top = sorted(snow["map_states"], key=lambda x: -x["high_risk_rate"])[:15]
fig, ax = plt.subplots(figsize=(8, 5.2))
bars = ax.barh([x["state_name"] for x in top], [x["high_risk_rate"] * 100 for x in top], color=NAVY); ax.invert_yaxis()
for r, x in zip(bars, top):
    ax.text(x["high_risk_rate"] * 100 + 0.05, r.get_y() + r.get_height() / 2, f"{x['high_risk_rate']*100:.1f}%", va="center", fontsize=8)
ax.set_title("Top 15 states by heavy-snow day rate (1995–2025)")
ax.set_xlabel("% of station-days with ≥10 cm in a day or ≥20 cm in 3 days")
fig.tight_layout(); fig.savefig(OUT / "eda_snowfall_states.png"); plt.close(fig)

# 4. Cleaning -----------------------------------------------------------------
fig, ax = plt.subplots(figsize=(9, 4))
raw = [data[c]["quality_report"]["original_record_count"] for c in ORDER]
clean = [data[c]["quality_report"]["cleaned_record_count"] for c in ORDER]
x = np.arange(len(ORDER)); ax.bar(x - .2, raw, .4, color=GREY, label="raw"); ax.bar(x + .2, clean, .4, color=GREEN, label="after cleaning")
for i, (a, b) in enumerate(zip(raw, clean)):
    if a != b:
        ax.text(i, max(a, b) * 1.02, f"−{a-b:,}", ha="center", fontsize=8, color=RED)
ax.set_xticks(x); ax.set_xticklabels([NAMES[c] for c in ORDER], fontsize=8)
ax.set_title("Records before vs after cleaning & validation"); ax.legend(frameon=False)
ax.ticklabel_format(axis="y", style="plain"); fig.tight_layout(); fig.savefig(OUT / "eda_cleaning.png"); plt.close(fig)

# 5. Model comparison -----------------------------------------------------------
CLS = ["snowfall", "storms", "drought", "floods", "precipitation"]
short = {"HistGradientBoosting": "HistGB", "RandomForest": "RF", "LogisticRegression": "LogReg", "MLP_NeuralNet": "MLP"}
fig, axes = plt.subplots(1, 5, figsize=(14, 3.8), sharey=True)
for a, c in zip(axes, CLS):
    m = meta(c); keys = list(m["candidates"]); f1 = [m["candidates"][k]["test"]["f1"] for k in keys]
    a.bar(range(len(keys)), f1, color=[GREEN if k == m["selected_model"] else GREY for k in keys])
    for i, v in enumerate(f1):
        a.text(i, v + .02, f"{v:.2f}", ha="center", fontsize=8)
    a.set_xticks(range(len(keys))); a.set_xticklabels([short.get(k, k) for k in keys], fontsize=8, rotation=20)
    a.set_title(f"{NAMES[c]}\n(selected on {m['primary_metric']})", fontsize=9); a.set_ylim(0, 1.12)
axes[0].set_ylabel("F1 on test set")
fig.suptitle("Candidate models per hazard: test F1 (green = model auto-selected by the category's primary metric)", fontweight="bold", y=1.04, fontsize=11)
fig.tight_layout(); fig.savefig(OUT / "ml_model_comparison.png", bbox_inches="tight"); plt.close(fig)

# 6. Snowfall evaluation ------------------------------------------------------
t = meta("snowfall")["candidates"]["XGBoost"]["test"]; cm = np.array(t["confusion_matrix"])
fig, ax = plt.subplots(1, 2, figsize=(10, 4.2))
ax[0].imshow(np.log10(cm + 1), cmap="Greens")
for i in range(2):
    for j in range(2):
        ax[0].text(j, i, f"{cm[i, j]:,}", ha="center", va="center", fontsize=12, fontweight="bold")
ax[0].set_xticks([0, 1]); ax[0].set_yticks([0, 1])
ax[0].set_xticklabels(["pred: calm", "pred: heavy snow"]); ax[0].set_yticklabels(["actual: calm", "actual: heavy snow"])
ax[0].set_title("Snowfall XGBoost: confusion matrix (test)")
labels = ["ROC-AUC", "Accuracy", "Recall", "Precision", "F1"]
scores = [t["roc_auc"], t["accuracy"], t["recall"], t["precision"], t["f1"]]
bars = ax[1].bar(labels, scores, color=[GREEN, GREEN, NAVY, RED, AMBER])
for r, v in zip(bars, scores):
    ax[1].text(r.get_x() + r.get_width() / 2, v + .02, f"{v:.3f}", ha="center", fontsize=9)
ax[1].set_ylim(0, 1.12); ax[1].set_title("Test metrics (heavy-snow day = rare class)")
fig.tight_layout(); fig.savefig(OUT / "ml_snowfall_evaluation.png"); plt.close(fig)
print("figures written to", OUT)
