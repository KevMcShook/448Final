"""Live terminal dashboard for The Commons multi-agent café.

  python live.py                                  # live LLM agents, 6 patrons, barista on
  python live.py --condition high_social_media    # any condition from run.py
  python live.py --n 8 --tick-delay 1.5           # more patrons, slower pacing
  python live.py --replay results/demo_events.json --patrons results/demo_patrons.csv
                                                  # offline backup: replay a recorded session (no API)
  python live.py --rule                           # rule-based baseline, no API (instant)

Ctrl-C to stop. Session is saved to results/live_*.{csv,json} when it finishes.
"""
from __future__ import annotations

import argparse
import asyncio
import json
import time
from collections import Counter, deque
from pathlib import Path

import pandas as pd
from rich.console import Console, Group
from rich.layout import Layout
from rich.live import Live
from rich.panel import Panel
from rich.table import Table
from rich.text import Text

from thirdspace.agents import BARISTA, LLMPolicy, RulePolicy
from thirdspace.personas import generate_population, with_overrides
from thirdspace.simulation import SESSION_MIN, Cafe, SimConfig, clock

CONDITIONS = {
    "baseline": ({}, False),
    "low_social_media": ({"social_media_hours": 0.5}, False),
    "high_social_media": ({"social_media_hours": 7.0}, False),
    "few_friends": ({"num_friends": 1}, False),
    "many_friends": ({"num_friends": 9}, False),
    "barista_host": ({}, True),
    "high_sm+barista": ({"social_media_hours": 7.0}, True),
}
STATE_STYLE = {
    "talking": ("💬", "bold dodger_blue1"), "listening": ("👂", "dodger_blue1"), "phone": ("📱", "dark_orange"),
    "solo": ("☕", "medium_purple1"), "counter": ("🧑‍🍳", "spring_green3"), "arrived": ("🚪", "grey62"),
    "left": ("👋", "grey42"), "waiting": ("·", "grey35"),
}
SPIN = "⠋⠙⠹⠸⠼⠴⠦⠧⠇⠏"


class Dashboard:
    def __init__(self, people, condition: str, backend: str, model: str):
        self.people = {p.name: p for p in people}
        self.condition, self.backend, self.model = condition, backend, model
        self.minute = 0
        self.state = {n: "waiting" for n in self.people}
        self.detail = {n: "" for n in self.people}
        self.arrive, self.left, self.dwell = {}, {}, {}
        self.mood = {}
        self.survey = {}
        self.thinking: dict[str, float] = {}
        self.feed: deque = deque(maxlen=200)
        self.thoughts: deque = deque(maxlen=6)
        self.counts = Counter()
        self.pairs = Counter()
        self.calls = 0
        self.t0 = time.time()
        self.tick_started = time.time()
        self.last_tick_secs = 0.0
        self.done = False

    # ------------------------------------------------------------------ events
    def on(self, kind, p):
        if kind == "tick":
            self.minute = p["minute"]
            self.tick_started = time.time()
        elif kind == "tick_done":
            self.last_tick_secs = time.time() - self.tick_started
        elif kind == "thinking":
            self.thinking[p["who"]] = time.time()
        elif kind == "decided":
            self.thinking.pop(p["who"], None)
            self.calls += 1
        elif kind == "mood":
            self.mood[p["who"]] = p["mood"]
        elif kind == "survey":
            self.survey[p["who"]] = (p["belonging"], p["return_likelihood"], p.get("reason", ""))
        elif kind == "event":
            self.event(p["ev"])

    def event(self, e):
        k, who, t = e["kind"], e.get("who"), e["clock"]
        self.minute = e["minute"]
        if k == "arrive":
            self.arrive[who] = e["minute"]
            self.state[who] = "arrived"
            self.detail[who] = "just walked in"
            self.feed.append(Text.assemble((f"{t} ", "grey50"), ("→ ", "green"), (who, "bold"), (" walks in", "grey70")))
        elif k == "leave":
            self.left[who] = e["minute"]
            self.dwell[who] = e["minutes"]
            self.state[who] = "left"
            self.detail[who] = e["reason"]
            self.counts["leave"] += 1
            line = Text.assemble((f"{t} ", "grey50"), ("← ", "red"), (who, "bold"),
                                 (f" leaves after {e['minutes']} min ", "grey70"), (f"({e['reason']})", "italic grey58"))
            self.feed.append(line)
            if e.get("thought"):
                self.thoughts.append((who, e["thought"]))
        elif k == "talk":
            to = e["to"]
            self.counts["talk"] += 1
            if to == BARISTA:
                self.state[who] = "counter"
                self.detail[who] = f"chatting with {BARISTA}"
                style = "spring_green3"
            else:
                self.state[who] = "talking"
                self.detail[who] = f"→ {to}"
                if self.state.get(to) not in ("talking", "left"):
                    self.state[to] = "listening"
                    self.detail[to] = f"← {who}"
                self.pairs[tuple(sorted((who, to)))] += 1
                style = "dodger_blue1"
            self.feed.append(Text.assemble((f"{t} ", "grey50"), (who, f"bold {style}"), (" → ", "grey50"),
                                           (to, f"bold {style}"), (": ", "grey50"), (f"“{e['text']}”", "white")))
            if e.get("thought"):
                self.thoughts.append((who, e["thought"]))
        elif k in ("barista_greet", "barista_intro"):
            self.counts["barista"] += 1
            verb = "introduces" if k == "barista_intro" else "greets"
            self.feed.append(Text.assemble((f"{t} ", "grey50"), ("☕ Riley ", "bold spring_green3"), (f"{verb} {e['to']}: ", "spring_green3"),
                                           (f"“{e['text']}”", "white")))
            if e.get("thought"):
                self.thoughts.append((BARISTA, e["thought"]))
        elif k in ("phone", "solo"):
            self.counts[k] += 1
            self.state[who] = k
            self.detail[who] = "scrolling" if k == "phone" else {"work": "working", "relax": "reading"}.get(self.people[who].goal, "sitting alone")
            if e.get("thought"):
                self.thoughts.append((who, e["thought"]))

    # ------------------------------------------------------------------ render
    def header(self):
        present = sum(1 for n in self.people if n in self.arrive and n not in self.left)
        cond = self.condition.replace("_", " ")
        t = Table.grid(expand=True)
        t.add_column(justify="left")
        t.add_column(justify="center")
        t.add_column(justify="right")
        prog = min(self.minute / SESSION_MIN, 1)
        bar = "█" * int(prog * 24) + "░" * (24 - int(prog * 24))
        t.add_row(
            Text.assemble(("☕ THE COMMONS ", "bold spring_green3"), ("multi-agent third-space simulation", "grey70")),
            Text.assemble((clock(self.minute), "bold white"), (f"  {bar}  ", "grey42"), (f"closes 6:00 pm", "grey58")),
            Text.assemble((f"condition: ", "grey58"), (cond, "bold yellow"), (f"   in café: ", "grey58"), (str(present), "bold")),
        )
        return Panel(t, border_style="grey35", padding=(0, 1))

    def room(self):
        t = Table(expand=True, box=None, padding=(0, 1), header_style="grey58")
        t.add_column("Agent", no_wrap=True)
        t.add_column("Social", justify="right", no_wrap=True)
        t.add_column("Friends", justify="right", no_wrap=True)
        t.add_column("Extra", justify="right", no_wrap=True)
        t.add_column("Here for", no_wrap=True)
        t.add_column("Now", no_wrap=True, ratio=1, overflow="ellipsis")
        t.add_column("Mood", justify="center", no_wrap=True, min_width=7)
        t.add_column("Stay", justify="right", no_wrap=True)
        spin = SPIN[int(time.time() * 10) % len(SPIN)]
        order = sorted(self.people, key=lambda n: (n not in self.arrive, n in self.left, self.arrive.get(n, 999)))
        for n in order:
            p = self.people[n]
            st = self.state[n]
            icon, style = STATE_STYLE[st]
            if n in self.thinking:
                now = Text.assemble((f"{spin} ", "bold yellow"), ("deciding…", "yellow"))
            elif st == "waiting":
                now = Text("not here yet", style="grey35")
            else:
                now = Text.assemble((f"{icon} ", ""), (self.detail[n] or st, style))
            if n in self.left:
                b = self.survey.get(n)
                mood = Text(f"★ {b[0]}/7" if b else "", style="grey58")
                stay = Text(f"{self.dwell[n]}m", style="grey58")
            elif n in self.arrive:
                m = self.mood.get(n)
                mood = Text("●" * m + "○" * (5 - m), style=["red", "dark_orange", "yellow", "green_yellow", "green"][m - 1]) if m else Text("")
                stay = Text(f"{self.minute - self.arrive[n]}m")
            else:
                mood, stay = Text(""), Text("")
            dim = "grey42" if st in ("waiting", "left") else ""
            sm_style = "dark_orange" if p.social_media_hours >= 5 else ""
            t.add_row(Text(n, style=f"bold {dim}"), Text(f"{p.social_media_hours:.1f}h", style=dim or sm_style),
                      Text(str(p.num_friends), style=dim), Text(f"{p.extraversion:.2f}", style=dim),
                      Text(p.goal.replace("_", " "), style=dim or "grey70"), now, mood, stay)
        bar = Text.assemble(("  ☕ Riley the barista: ", "spring_green3"),
                            ((f"{spin} deciding…", "yellow") if BARISTA in self.thinking else ("behind the counter", "grey58")))
        return Panel(Group(t, Text(""), bar), title="[bold]Agents in the room", title_align="left", border_style="dodger_blue1")

    def feed_panel(self, height):
        lines = list(self.feed)[-max(height - 2, 1):]
        body = Group(*lines) if lines else Text("Waiting for the first patron…", style="grey50")
        return Panel(body, title="[bold]Live conversation & events", title_align="left", border_style="grey50")

    def thoughts_panel(self):
        body = Group(*[Text.assemble((f"{w}: ", "bold medium_purple1"), (th, "italic grey78")) for w, th in self.thoughts]) \
            if self.thoughts else Text("Agents' private reasoning appears here.", style="grey50")
        return Panel(body, title="[bold]Inside their heads (private thoughts)", title_align="left", border_style="medium_purple1")

    def stats_panel(self):
        tot = sum(self.counts[k] for k in ("talk", "phone", "solo")) or 1
        t = Table.grid(padding=(0, 2))
        t.add_column(style="grey58")
        t.add_column(justify="right")
        t.add_row("talk", f"{self.counts['talk']}  ({100*self.counts['talk']/tot:.0f}%)")
        t.add_row("phone", f"{self.counts['phone']}  ({100*self.counts['phone']/tot:.0f}%)")
        t.add_row("solo", f"{self.counts['solo']}  ({100*self.counts['solo']/tot:.0f}%)")
        t.add_row("barista acts", str(self.counts["barista"]))
        t.add_row("conversation pairs", str(len(self.pairs)))
        if self.dwell:
            t.add_row("mean stay (left)", f"{sum(self.dwell.values())/len(self.dwell):.0f} min")
        if self.survey:
            t.add_row("mean belonging", f"{sum(v[0] for v in self.survey.values())/len(self.survey):.1f} / 7")
        if self.backend == "llm":
            t.add_row("LLM calls", str(self.calls))
            t.add_row("last tick", f"{self.last_tick_secs:.1f}s")
        t.add_row("elapsed", f"{time.time()-self.t0:.0f}s")
        title = "[bold]Session stats" + (" — [green]FINISHED" if self.done else "")
        return Panel(t, title=title, title_align="left", border_style="yellow")

    def render(self, console_height):
        lay = Layout()
        lay.split_column(Layout(self.header(), name="h", size=3), Layout(name="body"))
        lay["body"].split_row(Layout(name="left", ratio=11), Layout(name="right", ratio=9))
        room_h = len(self.people) + 7
        lay["left"].split_column(Layout(self.room(), name="room", size=room_h), Layout(self.thoughts_panel(), name="th"))
        feed_h = max(console_height - 3 - 14, 8)
        lay["right"].split_column(Layout(self.feed_panel(feed_h), name="feed"), Layout(self.stats_panel(), name="stats", size=14))
        return lay


def roster_intro(console: Console, people, condition):
    t = Table(title=f"Today's patrons — condition: {condition}", title_style="bold", header_style="grey58")
    for c in ["Name", "Age", "Occupation", "Social media", "Friends", "Extraversion", "Loneliness", "Here to"]:
        t.add_column(c)
    for p in people:
        t.add_row(p.name, str(p.age), p.occupation, f"{p.social_media_hours:.1f} h/day", str(p.num_friends),
                  f"{p.extraversion:.2f}", f"{p.loneliness:.2f}", p.goal.replace("_", " "))
    console.print(t)


def final_table(console: Console, cafe: Cafe):
    rows = cafe.patron_rows()
    t = Table(title="Outcomes", header_style="grey58")
    for c in ["Name", "Social media", "Friends", "Stayed", "Why left", "Talks", "Phone %", "Partners", "Belong", "Return"]:
        t.add_column(c)
    for r in sorted(rows, key=lambda r: -r["dwell_min"]):
        t.add_row(r["name"], f"{r['social_media_hours']:.1f}h", str(r["num_friends"]), f"{r['dwell_min']} min", r["leave_reason"],
                  str(r["talk_acts"]), f"{100*r['phone_share']:.0f}%", str(r["partners"]),
                  str(r["belonging"] or "–"), str(r["return_likelihood"] or "–"))
    console.print(t)
    return rows


async def run_live(args, console):
    overrides, barista = CONDITIONS[args.condition]
    people = with_overrides(generate_population(args.n, seed=args.seed), **overrides)
    if args.rule:
        policy, model = RulePolicy(args.seed), "rule-based"
    else:
        from thirdspace.llm import LLM
        llm = LLM(max_concurrency=16)
        policy, model = LLMPolicy(llm), llm.model
    roster_intro(console, people, args.condition)
    console.print(f"[grey58]backend: [bold]{model}[/]  ·  each row above is an independent agent; Riley the barista is "
                  f"{'ON' if barista else 'off'}.[/]")
    if not args.no_wait:
        console.input("[bold green]Press Enter to open the café…[/]")
    cafe = Cafe(people, policy, SimConfig(barista=barista, seed=args.seed, tick_delay=args.tick_delay))
    dash = Dashboard(people, args.condition, "rule" if args.rule else "llm", model)
    cafe.listeners.append(dash.on)
    with Live(dash.render(console.height), console=console, screen=True, refresh_per_second=10) as live:
        async def refresher():
            while not dash.done:
                live.update(dash.render(console.height))
                await asyncio.sleep(0.1)
        r = asyncio.create_task(refresher())
        await cafe.run()
        dash.done = True
        await r
        live.update(dash.render(console.height))
        if not args.no_wait:
            await asyncio.to_thread(console.input, "")  # hold the final frame until Enter
    rows = final_table(console, cafe)
    out = Path("results")
    out.mkdir(exist_ok=True)
    stamp = time.strftime("%H%M%S")
    pd.DataFrame([{**r, "condition": args.condition, "rep": stamp, "backend": "rule" if args.rule else "llm"} for r in rows]) \
        .to_csv(out / f"live_{stamp}_patrons.csv", index=False)
    (out / f"live_{stamp}_events.json").write_text(json.dumps([{**e, "condition": args.condition, "rep": stamp} for e in cafe.events]))
    console.print(f"[grey58]saved -> results/live_{stamp}_*  (replay: python live.py --replay results/live_{stamp}_events.json "
                  f"--patrons results/live_{stamp}_patrons.csv)[/]")


async def run_replay(args, console):
    events = json.loads(Path(args.replay).read_text())
    pats = pd.read_csv(args.patrons)
    if args.session:
        cond, rep = args.session.rsplit(":", 1)
        events = [e for e in events if e.get("condition") == cond and str(e.get("rep")) == rep]
        pats = pats[(pats.condition == cond) & (pats.rep.astype(str) == rep)]
    from thirdspace.personas import Persona
    people = [Persona(pid=r.pid, name=r["name"], age=int(r.age), occupation=r.occupation, social_media_hours=float(r.social_media_hours),
                      num_friends=int(r.num_friends), extraversion=float(r.extraversion), loneliness=float(r.loneliness),
                      free_time_hours=float(r.free_time_hours), goal=r.goal, interests=str(r.interests).split(";"))
              for _, r in pats.iterrows()]
    cond = events[0].get("condition", "replay") if events else "replay"
    dash = Dashboard(people, f"{cond} (replay)", "replay", "recorded")
    for _, r in pats.iterrows():
        if pd.notna(r.get("belonging")):
            dash.survey[r["name"]] = (int(r.belonging), int(r.return_likelihood), r.get("survey_reason", ""))
    by_min = {}
    for e in events:
        by_min.setdefault(e["minute"], []).append(e)
    with Live(dash.render(console.height), console=console, screen=True, refresh_per_second=10) as live:
        for m in sorted(by_min):
            dash.on("tick", {"minute": m})
            for e in by_min[m]:
                dash.on("event", {"ev": e})
                live.update(dash.render(console.height))
                await asyncio.sleep(args.tick_delay / max(len(by_min[m]), 1))
        dash.done = True
        live.update(dash.render(console.height))
        await asyncio.to_thread(console.input, "")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--condition", default="barista_host", choices=list(CONDITIONS))
    ap.add_argument("--n", type=int, default=6, help="number of patron agents")
    ap.add_argument("--seed", type=int, default=1000)
    ap.add_argument("--tick-delay", type=float, default=0.8, help="pause between 10-minute ticks (s)")
    ap.add_argument("--rule", action="store_true", help="use the rule-based baseline (no API calls)")
    ap.add_argument("--replay", help="events JSON to replay instead of running live")
    ap.add_argument("--patrons", help="patrons CSV for --replay")
    ap.add_argument("--session", help="for multi-session files: condition:rep, e.g. barista_host:0")
    ap.add_argument("--no-wait", action="store_true", help="don't pause for Enter at start/end")
    args = ap.parse_args()
    console = Console()
    try:
        asyncio.run(run_replay(args, console) if args.replay else run_live(args, console))
    except KeyboardInterrupt:
        console.print("\n[yellow]stopped.[/]")


if __name__ == "__main__":
    main()
