"""CLI: run simulations and save results.

  python run.py demo                      # one verbose LLM session (live transcript)
  python run.py experiment --reps 3       # full factorial of conditions, saved to results/
  python run.py rule --reps 30            # rule-based baseline only (free, no API calls)
"""
from __future__ import annotations

import argparse
import asyncio
import json
import time
from pathlib import Path

import pandas as pd

from thirdspace.agents import LLMPolicy, RulePolicy
from thirdspace.llm import LLM
from thirdspace.personas import generate_population, with_overrides
from thirdspace.simulation import Cafe, SimConfig

OUT = Path("results")


def make_conditions(args) -> list[dict]:
    """Each condition = how the population is manipulated + environment settings."""
    conds = [{"name": "baseline", "overrides": {}, "barista": False, "notify": 1.0}]
    conds += [
        {"name": "low_social_media", "overrides": {"social_media_hours": 0.5}, "barista": False, "notify": 1.0},
        {"name": "high_social_media", "overrides": {"social_media_hours": 7.0}, "barista": False, "notify": 1.0},
        {"name": "few_friends", "overrides": {"num_friends": 1}, "barista": False, "notify": 1.0},
        {"name": "many_friends", "overrides": {"num_friends": 9}, "barista": False, "notify": 1.0},
        {"name": "barista_host", "overrides": {}, "barista": True, "notify": 1.0},
        {"name": "high_sm+barista", "overrides": {"social_media_hours": 7.0}, "barista": True, "notify": 1.0},
    ]
    return conds


async def one_run(cond: dict, rep: int, n: int, backend: str, llm: LLM | None, verbose=False):
    people = generate_population(n, seed=1000 + rep)  # same population across conditions for a given rep
    people = with_overrides(people, **cond["overrides"])
    seed = 7 * rep + 1
    policy = LLMPolicy(llm) if backend == "llm" else RulePolicy(seed)
    cafe = Cafe(people, policy, SimConfig(barista=cond["barista"], seed=seed, notify_scale=cond["notify"], verbose=verbose))
    await cafe.run()
    rows = cafe.patron_rows()
    for r in rows:
        r.update(condition=cond["name"], rep=rep, backend=backend)
    return rows, cafe.events


async def demo(args):
    llm = LLM(max_concurrency=args.concurrency)
    cond = next(c for c in make_conditions(args) if c["name"] == args.condition)
    people = generate_population(args.n, seed=1000)
    print("\n=== Patrons ===")
    for p in people:
        print(f"{p.name:8s} age {p.age:2d} {p.occupation:28s} SM {p.social_media_hours:3.1f}h friends {p.num_friends:2d} "
              f"extra {p.extraversion:.2f} lonely {p.loneliness:.2f} goal {p.goal}")
    print(f"\n=== Session ({cond['name']}) ===")
    rows, events = await one_run(cond, 0, args.n, "llm", llm, verbose=True)
    df = pd.DataFrame(rows)
    OUT.mkdir(exist_ok=True)
    df.to_csv(OUT / "demo_patrons.csv", index=False)
    (OUT / "demo_events.json").write_text(json.dumps([{**e, "condition": cond["name"], "rep": 0} for e in events]))
    print(f"saved -> {OUT}/demo_*.  Rebuild the viewer with: python export_viewer.py")
    print("\n=== Outcomes ===")
    print(df[["name", "dwell_min", "leave_reason", "talk_acts", "phone_share", "partners", "belonging", "return_likelihood"]]
          .round(2).to_string(index=False))
    print("\nLLM usage:", dict(llm.stats))


async def experiment(args):
    OUT.mkdir(exist_ok=True)
    llm = LLM(max_concurrency=args.concurrency)
    conds = make_conditions(args)
    jobs = [(c, r) for r in range(args.reps) for c in conds]
    all_rows, all_events = [], []
    t0 = time.time()
    done = 0
    sem = asyncio.Semaphore(args.parallel_runs)

    async def work(c, r):
        nonlocal done
        async with sem:
            rows, ev = await one_run(c, r, args.n, "llm", llm)
        done += 1
        print(f"[{done}/{len(jobs)}] {c['name']} rep {r}  ({time.time()-t0:.0f}s, calls {llm.stats['calls']})", flush=True)
        return rows, [{**e, "condition": c["name"], "rep": r} for e in ev]

    for rows, ev in await asyncio.gather(*(work(c, r) for c, r in jobs)):
        all_rows += rows
        all_events += ev
    pd.DataFrame(all_rows).to_csv(OUT / "llm_patrons.csv", index=False)
    (OUT / "llm_events.json").write_text(json.dumps(all_events))
    (OUT / "llm_usage.json").write_text(json.dumps(dict(llm.stats)))
    print("done; usage:", dict(llm.stats))


async def rule(args):
    OUT.mkdir(exist_ok=True)
    conds = make_conditions(args)
    rows = []
    for r in range(args.reps):
        for c in conds:
            rr, _ = await one_run(c, r, args.n, "rule", None)
            rows += rr
    pd.DataFrame(rows).to_csv(OUT / "rule_patrons.csv", index=False)
    print(f"wrote {len(rows)} rows")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("mode", choices=["demo", "experiment", "rule"])
    ap.add_argument("--n", type=int, default=8, help="patrons per session")
    ap.add_argument("--reps", type=int, default=3)
    ap.add_argument("--condition", default="baseline")
    ap.add_argument("--concurrency", type=int, default=12)
    ap.add_argument("--parallel-runs", type=int, default=4)
    a = ap.parse_args()
    asyncio.run({"demo": demo, "experiment": experiment, "rule": rule}[a.mode](a))
