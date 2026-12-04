"""Bundle recorded sessions + summary stats into a single offline HTML viewer.

  python export_viewer.py        # -> viewer/index.html (open in any browser, no server needed)
"""
from __future__ import annotations

import json
from pathlib import Path

import pandas as pd

R = Path("results")
OUT = Path("viewer")
TEMPLATE = Path("viewer_template.html")
COND_ORDER = ["baseline", "low_social_media", "high_social_media", "few_friends", "many_friends",
              "barista_host", "high_sm+barista"]


def sessions_from(prefix: str, label_prefix: str = ""):
    pf, ef = R / f"{prefix}_patrons.csv", R / f"{prefix}_events.json"
    if not (pf.exists() and ef.exists()):
        return []
    pat = pd.read_csv(pf)
    ev = pd.DataFrame(json.loads(ef.read_text()))
    out = []
    for (cond, rep), g in pat.groupby(["condition", "rep"]):
        e = ev[(ev.condition == cond) & (ev.rep == rep)].drop(columns=["condition", "rep"])
        out.append({
            "id": f"{prefix}:{cond}:{rep}",
            "label": f"{label_prefix}{cond} · run {rep + 1}",
            "condition": cond,
            "patrons": json.loads(g.drop(columns=["condition", "rep", "backend"], errors="ignore").to_json(orient="records")),
            "events": json.loads(e.to_json(orient="records")),
        })
    return out


def summary(prefix: str):
    f = R / f"{prefix}_patrons.csv"
    if not f.exists():
        return None
    d = pd.read_csv(f)
    cols = ["dwell_min", "talk_acts", "partners", "phone_share", "belonging", "return_likelihood"]
    if "mean_mood" in d:
        cols.append("mean_mood")
    g = d.groupby("condition")[cols].mean().reindex(COND_ORDER).dropna(how="all")
    return {"conditions": list(g.index), "metrics": {c: [None if pd.isna(v) else round(float(v), 3) for v in g[c]] for c in cols}}


def main():
    live = []
    for pf in sorted(R.glob("live_*_patrons.csv")):
        stamp = pf.name[len("live_"):-len("_patrons.csv")]
        live += sessions_from(f"live_{stamp}", f"LIVE {stamp}: ")
    sessions = sessions_from("demo", "LIVE DEMO: ") + live + sessions_from("llm")
    sessions.sort(key=lambda s: (not (s["id"].startswith("demo") or s["id"].startswith("live")),
                                 COND_ORDER.index(s["condition"]) if s["condition"] in COND_ORDER else 99, s["id"]))
    data = {"sessions": sessions, "summary": {"llm": summary("llm"), "rule": summary("rule")}}
    OUT.mkdir(exist_ok=True)
    html = TEMPLATE.read_text().replace("/*__DATA__*/null", json.dumps(data).replace("</", "<\\/"))
    (OUT / "index.html").write_text(html)
    print(f"wrote {OUT/'index.html'} with {len(sessions)} sessions")


if __name__ == "__main__":
    main()
