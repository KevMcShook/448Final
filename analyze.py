"""Analysis: tables + figures for the report.

  python analyze.py            # reads results/{llm,rule}_patrons.csv, writes results/figures + results/tables.md
"""
from __future__ import annotations

import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import statsmodels.formula.api as smf
from scipy import stats

R = Path("results")
FIG = R / "figures"
FIG.mkdir(parents=True, exist_ok=True)

# validated reference palette (dataviz skill, light mode)
BLUE, ORANGE, AQUA, YELLOW, MAGENTA, GREEN, VIOLET, RED = (
    "#257de0", "#f47230", "#00b894", "#f2a600", "#ee7fac", "#008a17", "#6a4ce2", "#ec4647")
INK, INK2, GRID = "#191919", "#666666", "#e6e6e6"
COND_ORDER = ["baseline", "low_social_media", "high_social_media", "few_friends", "many_friends",
              "barista_host", "high_sm+barista"]
COND_LABEL = {"baseline": "Baseline", "low_social_media": "Low social media (0.5 h)",
              "high_social_media": "High social media (7 h)", "few_friends": "Few friends (1)",
              "many_friends": "Many friends (9)", "barista_host": "Barista host on",
              "high_sm+barista": "High SM + barista"}
METRICS = ["dwell_min", "talk_acts", "partners", "reciprocal_ties", "phone_share", "belonging", "return_likelihood"]

plt.rcParams.update({
    "font.family": "DejaVu Sans", "font.size": 10, "axes.edgecolor": INK2, "axes.labelcolor": INK,
    "xtick.color": INK2, "ytick.color": INK2, "axes.spines.top": False, "axes.spines.right": False,
    "axes.grid": True, "grid.color": GRID, "grid.linewidth": 0.8, "axes.axisbelow": True,
    "figure.dpi": 150, "savefig.bbox": "tight",
})


def load(name):
    p = R / f"{name}_patrons.csv"
    return pd.read_csv(p) if p.exists() else None


def ci95(x):
    x = pd.Series(x).dropna()
    if len(x) < 2:
        return np.nan
    return 1.96 * x.std(ddof=1) / np.sqrt(len(x))


def condition_table(df):
    g = df.groupby("condition")
    out = pd.DataFrame({m: g[m].mean() for m in METRICS}).reindex(COND_ORDER)
    out["n"] = g.size()
    out["left_voluntarily_%"] = 100 * g["censored"].apply(lambda s: 1 - s.mean())
    return out


def effect_tests(df):
    """Paired comparison vs baseline: same persona (pid, rep) in both conditions."""
    base = df[df.condition == "baseline"].set_index(["rep", "pid"])
    rows = []
    for c in COND_ORDER[1:]:
        other = df[df.condition == c].set_index(["rep", "pid"])
        j = base.join(other, how="inner", lsuffix="_b", rsuffix="_c")
        for m in ["dwell_min", "talk_acts", "phone_share", "belonging"]:
            d = (j[f"{m}_c"] - j[f"{m}_b"]).dropna()
            if len(d) < 3:
                continue
            t = stats.ttest_1samp(d, 0)
            rows.append({"condition": c, "metric": m, "mean_diff": d.mean(), "ci95": ci95(d), "p": t.pvalue, "n_pairs": len(d)})
    return pd.DataFrame(rows)


def regression(df):
    """Attribute-level model on the baseline condition (natural attribute variation)."""
    d = df[df.condition == "baseline"].copy()
    d["is_work"] = (d.goal == "work").astype(int)
    d["is_meet"] = (d.goal == "meet").astype(int)
    out = {}
    for y in ["dwell_min", "talk_acts", "belonging"]:
        dd = d.dropna(subset=[y])
        if len(dd) < 15:
            continue
        # 24 patrons in 3 sessions: clustered SEs are unreliable with 3 clusters, so use HC3 and report as descriptive
        m = smf.ols(f"{y} ~ social_media_hours + num_friends + extraversion + loneliness + is_work + is_meet", data=dd).fit(
            cov_type="HC3")
        out[y] = m
    return out


def kaplan_meier(t, event):
    order = np.argsort(t)
    t, event = np.asarray(t)[order], np.asarray(event)[order]
    times, surv, s = [0], [1.0], 1.0
    at_risk = len(t)
    for u in np.unique(t):
        d = event[t == u].sum()
        if d:
            s *= 1 - d / at_risk
            times.append(u)
            surv.append(s)
        at_risk -= (t == u).sum()
    return np.array(times), np.array(surv)


# ------------------------------------------------------------------ figures
def fig_condition_bars(tab_llm, tab_rule, metric, ylabel, fname, title):
    fig, ax = plt.subplots(figsize=(8, 3.6))
    x = np.arange(len(COND_ORDER))
    w = 0.38
    ax.bar(x - w / 2 - 0.01, tab_llm[metric], w, color=BLUE, label="LLM agents", zorder=2)
    if tab_rule is not None:
        ax.bar(x + w / 2 + 0.01, tab_rule[metric], w, color=ORANGE, label="Rule-based baseline", zorder=2)
    for xi, v in zip(x, tab_llm[metric]):
        ax.text(xi - w / 2, v, f"{v:.0f}" if v >= 10 else f"{v:.2f}", ha="center", va="bottom", fontsize=7.5, color=INK)
    ax.set_xticks(x, [COND_LABEL[c] for c in COND_ORDER], rotation=25, ha="right")
    ax.set_ylabel(ylabel)
    ax.set_title(title, loc="left", color=INK, fontsize=11)
    ax.legend(frameon=False, loc="upper right")
    ax.grid(axis="x", visible=False)
    fig.savefig(FIG / fname)
    plt.close(fig)


def fig_survival(df, fname, title, conds, colors):
    fig, ax = plt.subplots(figsize=(6.4, 3.8))
    for c, col in zip(conds, colors):
        d = df[df.condition == c]
        t, s = kaplan_meier(d.dwell_min.values, (~d.censored).values.astype(int))
        ax.step(t, s, where="post", color=col, lw=2, label=COND_LABEL[c])
    ax.set_xlabel("Minutes since arrival")
    ax.set_ylabel("Share still in café")
    ax.set_ylim(0, 1.02)
    ax.set_title(title, loc="left", color=INK, fontsize=11)
    ax.legend(frameon=False, fontsize=8.5)
    fig.savefig(FIG / fname)
    plt.close(fig)


def fig_scatter(df, x, y, xlabel, ylabel, fname, title):
    d = df[df.condition == "baseline"]
    fig, ax = plt.subplots(figsize=(5.2, 3.6))
    ax.scatter(d[x], d[y], s=36, color=BLUE, edgecolor="white", linewidth=1, zorder=3)
    if d[x].nunique() > 1:
        b = np.polyfit(d[x], d[y], 1)
        xs = np.linspace(d[x].min(), d[x].max(), 50)
        ax.plot(xs, np.polyval(b, xs), color=INK2, lw=1.5, ls="--", zorder=2)
        r, p = stats.pearsonr(d[x], d[y])
        ax.text(0.98, 0.95, f"r = {r:.2f}, p = {p:.3f}", transform=ax.transAxes, ha="right", va="top", fontsize=9, color=INK)
    ax.set_xlabel(xlabel)
    ax.set_ylabel(ylabel)
    ax.set_title(title, loc="left", color=INK, fontsize=11)
    fig.savefig(FIG / fname)
    plt.close(fig)


def fig_actions(df, fname):
    g = df.groupby("condition")[["talk_acts", "phone_ticks", "solo_ticks", "staff_talk"]].sum().reindex(COND_ORDER)
    share = g.div(g.sum(axis=1), axis=0)
    fig, ax = plt.subplots(figsize=(8, 3.4))
    left = np.zeros(len(share))
    labels = {"talk_acts": "Talk to patron", "staff_talk": "Talk to barista", "phone_ticks": "Phone", "solo_ticks": "Solo"}
    for col, colr in zip(["talk_acts", "staff_talk", "phone_ticks", "solo_ticks"], [BLUE, AQUA, ORANGE, VIOLET]):
        ax.barh(range(len(share)), share[col], left=left, color=colr, label=labels[col], edgecolor="white", linewidth=2, zorder=2)
        left += share[col].values
    ax.set_yticks(range(len(share)), [COND_LABEL[c] for c in COND_ORDER])
    ax.invert_yaxis()
    ax.set_xlim(0, 1)
    ax.set_xlabel("Share of patron time (10-min ticks)")
    ax.set_title("How LLM patrons spend their time", loc="left", color=INK, fontsize=11)
    ax.legend(frameon=False, ncol=4, loc="upper center", bbox_to_anchor=(0.45, -0.18))
    ax.grid(axis="y", visible=False)
    fig.savefig(FIG / fname)
    plt.close(fig)


def main():
    llm, rule = load("llm"), load("rule")
    md = []
    if llm is None:
        print("no LLM results yet")
        return
    tl = condition_table(llm)
    tr = condition_table(rule) if rule is not None else None
    md += ["## Condition means — LLM agents\n", tl.round(2).to_markdown(), "\n"]
    if tr is not None:
        md += ["## Condition means — rule-based baseline\n", tr.round(2).to_markdown(), "\n"]
    et = effect_tests(llm)
    md += ["## Paired effects vs baseline (LLM agents; same persona & seed)\n", et.round(3).to_markdown(index=False), "\n"]
    if rule is not None:
        etr = effect_tests(rule)
        md += ["## Paired effects vs baseline (rule baseline)\n", etr.round(3).to_markdown(index=False), "\n"]
    for y, m in regression(llm).items():
        md += [f"## OLS: {y} ~ attributes (LLM, baseline condition, HC3 robust SE; descriptive, n=24)\n",
               m.summary2().tables[1].round(3).to_markdown(), f"\nR² = {m.rsquared:.3f}, n = {int(m.nobs)}\n"]

    # behavioral realism / diversity metrics
    def diversity(df):
        b = df[df.condition == "baseline"]
        return {
            "dwell CV": b.dwell_min.std() / b.dwell_min.mean(),
            "% never talked to a patron": 100 * (b.talk_acts == 0).mean(),
            "% left voluntarily": 100 * (~b.censored).mean(),
            "corr(extraversion, talk_acts)": b[["extraversion", "talk_acts"]].corr().iloc[0, 1],
            "corr(SM hours, phone_share)": b[["social_media_hours", "phone_share"]].corr().iloc[0, 1],
            "corr(talk_acts, belonging)": b[["talk_acts", "belonging"]].corr().iloc[0, 1],
        }
    dv = pd.DataFrame({"LLM": diversity(llm), **({"Rule": diversity(rule)} if rule is not None else {})})
    md += ["## Behavioral diversity / coherence (baseline condition)\n", dv.round(3).to_markdown(), "\n"]

    usage = R / "llm_usage.json"
    if usage.exists():
        u = json.loads(usage.read_text())
        md += ["## LLM usage\n", "\n".join(f"- {k}: {v}" for k, v in u.items()), "\n"]

    (R / "tables.md").write_text("\n".join(md))
    print("\n".join(md))

    fig_condition_bars(tl, tr, "dwell_min", "Mean minutes in café", "dwell_by_condition.png", "How long patrons stay, by condition")
    fig_condition_bars(tl, tr, "talk_acts", "Talk acts per patron", "talk_by_condition.png", "Conversation volume, by condition")
    fig_condition_bars(tl, tr, "belonging", "Exit-survey belonging (1–7)", "belonging_by_condition.png", "Sense of belonging, by condition")
    fig_survival(llm, "survival_social_media.png", "Who's still here? Social-media manipulation (LLM)",
                 ["low_social_media", "baseline", "high_social_media"], [BLUE, INK2, ORANGE])
    fig_survival(llm, "survival_barista.png", "Who's still here? Barista host intervention (LLM)",
                 ["baseline", "barista_host", "high_social_media", "high_sm+barista"], [INK2, BLUE, ORANGE, AQUA])
    fig_scatter(llm, "social_media_hours", "phone_share", "Social media (hours/day)", "Share of visit on phone",
                "scatter_sm_phone.png", "Phone habits carry into the café")
    fig_scatter(llm, "extraversion", "talk_acts", "Extraversion (0–1)", "Talk acts", "scatter_extra_talk.png",
                "Extraverts talk more")
    fig_scatter(llm, "talk_acts", "dwell_min", "Talk acts", "Minutes in café", "scatter_talk_dwell.png",
                "Conversation and length of stay")
    fig_actions(llm, "time_allocation.png")
    print("figures ->", FIG)


if __name__ == "__main__":
    main()
