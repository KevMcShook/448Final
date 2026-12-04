"""The third-space environment: a café session simulated in 10-minute ticks.

Each tick, every present patron agent receives a partial observation of the room
and its own inbox, and all agents decide simultaneously. The environment then
resolves actions: messages are delivered to inboxes for the next tick, mutual
talk becomes a conversation, leaving triggers an exit survey."""
from __future__ import annotations

import asyncio
import random
from collections import Counter
from dataclasses import dataclass, field

from .agents import BARISTA, TICK_MIN, Observation, OtherView, RoomView
from .personas import Persona

OPEN_HOUR = 14  # 2:00 pm
SESSION_MIN = 240  # café open 4 hours in the simulated session
ARRIVAL_WINDOW = 150  # patrons arrive during the first 2.5 hours

INTEREST_CUES = {
    "indie music": "has band pins on their bag", "basketball": "is wearing a basketball jersey",
    "cooking": "is flipping through a cookbook", "video games": "has a gaming-controller sticker on their laptop",
    "gardening": "has dirt-stained gardening gloves in a tote", "local politics": "is reading the local paper's city-council page",
    "film": "has a film-festival tote bag", "hiking": "is wearing hiking boots and a trail-race shirt",
    "tech startups": "has a startup-conference lanyard", "poetry": "is writing in a small notebook",
    "soccer": "is wearing a soccer scarf", "anime": "has an anime keychain", "history": "is carrying a thick history book",
    "fashion": "is very stylishly dressed", "astronomy": "has a NASA hoodie", "board games": "has a board-game café punch card",
    "photography": "has a film camera on the table", "true-crime podcasts": "is wearing earbuds and smiling at a podcast",
}


def clock(minute: int) -> str:
    h, m = divmod(OPEN_HOUR * 60 + minute, 60)
    return f"{(h - 1) % 12 + 1}:{m:02d} {'pm' if h >= 12 else 'am'}"


@dataclass
class PatronState:
    persona: Persona
    arrive: int
    present: bool = False
    left_at: int | None = None
    leave_reason: str = ""
    activity: str = "just arrived"
    last_action: str = ""
    inbox: list[str] = field(default_factory=list)
    spoke_to_me: list[str] = field(default_factory=list)
    my_partners: list[str] = field(default_factory=list)
    memory: list[str] = field(default_factory=list)
    said_to: Counter = field(default_factory=Counter)  # name -> talk acts I directed at them
    heard_from: Counter = field(default_factory=Counter)  # name -> talk acts they directed at me
    actions: Counter = field(default_factory=Counter)
    barista_approaches: int = 0
    moods: list[int] = field(default_factory=list)
    streak_action: str = ""
    streak_len: int = 0
    survey: dict | None = None
    fallbacks: int = 0

    @property
    def free_minutes(self) -> int:
        return int(self.persona.free_time_hours * 60)


@dataclass
class SimConfig:
    barista: bool = False
    seed: int = 0
    notify_scale: float = 1.0  # multiplies the per-tick chance of a phone notification
    verbose: bool = False
    tick_delay: float = 0.0  # seconds to pause after each tick (for live viewing)


class Cafe:
    def __init__(self, people: list[Persona], policy, cfg: SimConfig):
        self.cfg = cfg
        self.policy = policy
        self.rng = random.Random(cfg.seed)
        arrivals = sorted(self.rng.randrange(0, ARRIVAL_WINDOW // TICK_MIN) * TICK_MIN for _ in people)
        order = people[:]
        self.rng.shuffle(order)
        self.patrons = {p.name: PatronState(p, a) for p, a in zip(order, arrivals)}
        self.events: list[dict] = []
        self.edges: Counter = Counter()  # undirected pair -> number of talk acts
        self.barista_log: list[str] = []
        self.minute = 0
        self.listeners: list = []  # callables(kind, payload) for live viewers

    # ---------------------------------------------------------------- helpers
    def emit(self, kind: str, **payload):
        for fn in self.listeners:
            fn(kind, payload)

    async def _timed(self, who: str, coro):
        self.emit("thinking", who=who)
        try:
            res = await coro
        finally:
            self.emit("decided", who=who)
        return res

    def present(self) -> list[PatronState]:
        return [s for s in self.patrons.values() if s.present]

    def log(self, kind: str, **kw):
        ev = {"minute": self.minute, "clock": clock(self.minute), "kind": kind, **kw}
        self.events.append(ev)
        if self.cfg.verbose:
            print(_fmt_event(ev))
        self.emit("event", ev=ev)

    def cue(self, s: PatronState) -> str:
        return INTEREST_CUES.get(s.persona.interests[0], "")

    def observation(self, s: PatronState) -> Observation:
        others = [OtherView(o.persona.name, o.activity, o.my_partners, self.cue(o))
                  for o in self.present() if o is not s]
        notif_p = min(0.85, self.cfg.notify_scale * s.persona.social_media_hours / 8)
        return Observation(
            clock=clock(self.minute),
            minutes_present=self.minute - s.arrive,
            free_minutes=s.free_minutes,
            others=others,
            inbox=list(s.inbox),
            spoke_to_me=list(s.spoke_to_me),
            my_partners=list(s.my_partners),
            notification=self.rng.random() < notif_p,
            memory=s.memory,
            talk_counts=dict(s.said_to + s.heard_from),
            closing_soon=self.minute >= SESSION_MIN - 20,
            streak=(f"{ {'phone': 'on your phone', 'solo': 'keeping to yourself'}[s.streak_action]} for the last "
                    f"{s.streak_len} turns ({s.streak_len * TICK_MIN} minutes)"
                    if s.streak_action in ("phone", "solo") and s.streak_len >= 2 else ""),
        )

    # ---------------------------------------------------------------- main loop
    async def run(self) -> "Cafe":
        for self.minute in range(0, SESSION_MIN, TICK_MIN):
            self.emit("tick", minute=self.minute)
            await self.step()
            self.emit("tick_done", minute=self.minute)
            if self.cfg.tick_delay:
                await asyncio.sleep(self.cfg.tick_delay)
        # close: everyone still present leaves (right-censored)
        self.minute = SESSION_MIN
        await asyncio.gather(*(self.depart(s, "café closed") for s in self.present()))
        return self

    async def step(self):
        # arrivals
        for s in self.patrons.values():
            if not s.present and s.left_at is None and s.arrive == self.minute:
                s.present = True
                s.activity = "just arrived, ordering a drink"
                self.log("arrive", who=s.persona.name)
        # obligations end free time
        due = [s for s in self.present() if self.minute - s.arrive >= s.free_minutes]
        await asyncio.gather(*(self.depart(s, "ran out of free time") for s in due))

        present = self.present()
        if not present:
            return
        obs = {s.persona.name: self.observation(s) for s in present}
        room = self.room_view() if self.cfg.barista else None

        tasks = [self._timed(s.persona.name, self.policy.patron(s.persona, obs[s.persona.name])) for s in present]
        if room is not None:
            tasks.append(self._timed(BARISTA, self.policy.barista(room)))
        results = await asyncio.gather(*tasks)
        decisions = dict(zip([s.persona.name for s in present], results[: len(present)]))
        barista_dec = results[-1] if room is not None else None

        # clear per-tick state; new messages go to next tick's inbox
        for s in present:
            s.inbox, s.spoke_to_me, s.my_partners = [], [], []

        names = {s.persona.name for s in present}
        leaving = []
        for s in present:
            d = decisions[s.persona.name]
            if d is None:
                s.fallbacks += 1
                action, target, utt, thought = "solo", "", "", "(no decision)"
            else:
                action, target, utt, thought = d.action, d.target.strip(), d.utterance.strip(), d.thought
                self.emit("mood", who=s.persona.name, mood=max(1, min(5, d.mood)))
            if obs[s.persona.name].notification:
                s.memory.append(f"{clock(self.minute)}: your phone buzzed.")
            if action == "talk" and target == BARISTA:
                s.actions["staff_talk"] += 1
                s.activity = f"chatting with {BARISTA} at the counter"
                s.memory.append(f"{clock(self.minute)}: You chatted briefly with {BARISTA} at the counter.")
                self.log("talk", who=s.persona.name, to=BARISTA, text=utt, thought=thought)
                continue
            if action == "talk" and target not in names - {s.persona.name}:
                action = "solo"  # invalid or absent target
            s.actions[action] += 1
            s.last_action = action
            if d is not None:
                s.moods.append(max(1, min(5, d.mood)))
            s.streak_len = s.streak_len + 1 if action == s.streak_action else 1
            s.streak_action = action
            if action == "talk":
                tgt = self.patrons[target]
                tgt.inbox.append(f'{s.persona.name} said to you: "{utt}"')
                tgt.spoke_to_me.append(s.persona.name)
                tgt.memory.append(f'{clock(self.minute)}: {s.persona.name} said to you: "{utt}"')
                s.my_partners.append(target)
                s.said_to[target] += 1
                tgt.heard_from[s.persona.name] += 1
                s.memory.append(f'{clock(self.minute)}: You said to {target}: "{utt}"')
                s.activity = f"talking with {target}"
                self.edges[tuple(sorted((s.persona.name, target)))] += 1
                self.log("talk", who=s.persona.name, to=target, text=utt, thought=thought)
            elif action == "phone":
                s.activity = "looking at their phone"
                s.memory.append(f"{clock(self.minute)}: You scrolled on your phone.")
                self.log("phone", who=s.persona.name, thought=thought)
            elif action == "solo":
                s.activity = {"work": "working on a laptop", "relax": "reading with a coffee"}.get(
                    s.persona.goal, "sitting alone with a coffee")
                s.memory.append(f"{clock(self.minute)}: You kept to yourself ({s.activity}).")
                self.log("solo", who=s.persona.name, thought=thought)
            elif action == "leave":
                leaving.append((s, thought))
        # someone being spoken to is "in conversation" even if they did something else
        for s in present:
            if s.spoke_to_me and s.last_action != "talk" and s.last_action != "leave":
                s.activity = f"being talked to by {', '.join(s.spoke_to_me)}"

        if barista_dec is not None:
            self.apply_barista(barista_dec, names)
        await asyncio.gather(*(self.depart(s, "chose to leave", thought) for s, thought in leaving))

    def room_view(self) -> RoomView:
        return RoomView(
            clock=clock(self.minute),
            patrons=[(s.persona.name, self.minute - s.arrive, s.activity, s.my_partners, self.cue(s), s.barista_approaches)
                     for s in self.present()],
            recent_barista=self.barista_log,
        )

    def apply_barista(self, d, names: set[str]):
        a, b, utt = d.target_a.strip(), d.target_b.strip(), d.utterance.strip()
        t = clock(self.minute)
        if d.action == "greet" and a in names:
            s = self.patrons[a]
            s.barista_approaches += 1
            s.inbox.append(f'{BARISTA} the barista greeted you: "{utt}"')
            s.memory.append(f'{t}: {BARISTA} the barista greeted you: "{utt}"')
            self.barista_log.append(f"greeted {a}")
            self.log("barista_greet", who=BARISTA, to=a, text=utt, thought=d.thought)
        elif d.action == "introduce" and a in names and b in names and a != b:
            for x, y in ((a, b), (b, a)):
                s = self.patrons[x]
                s.barista_approaches += 1
                s.inbox.append(f'{BARISTA} the barista introduced you to {y}: "{utt}"')
                s.memory.append(f'{t}: {BARISTA} the barista introduced you to {y}: "{utt}"')
            self.barista_log.append(f"introduced {a} and {b}")
            self.log("barista_intro", who=BARISTA, to=f"{a} & {b}", text=utt, thought=d.thought)

    async def depart(self, s: PatronState, why: str, thought: str = ""):
        s.present = False
        s.left_at = self.minute
        s.leave_reason = why
        mins = self.minute - s.arrive
        self.log("leave", who=s.persona.name, reason=why, minutes=mins, thought=thought)
        sv = await self._timed(s.persona.name, self.policy.survey(s.persona, mins, s.memory, why))
        s.survey = sv.model_dump() if sv is not None else None
        if s.survey:
            self.emit("survey", who=s.persona.name, **s.survey)

    # ---------------------------------------------------------------- outputs
    def patron_rows(self) -> list[dict]:
        rows = []
        for s in self.patrons.values():
            partners_talked_to = set(s.said_to)
            partners_heard_from = set(s.heard_from)
            reciprocal = partners_talked_to & partners_heard_from
            ticks = max(sum(s.actions.values()), 1)
            rows.append({
                **s.persona.to_row(),
                "arrive_min": s.arrive,
                "dwell_min": (s.left_at if s.left_at is not None else SESSION_MIN) - s.arrive,
                "leave_reason": s.leave_reason,
                "censored": s.leave_reason != "chose to leave",
                "talk_acts": s.actions["talk"],
                "phone_ticks": s.actions["phone"],
                "solo_ticks": s.actions["solo"],
                "staff_talk": s.actions["staff_talk"],
                "phone_share": s.actions["phone"] / ticks,
                "partners": len(partners_talked_to | partners_heard_from),
                "reciprocal_ties": len(reciprocal),
                "barista_approaches": s.barista_approaches,
                "mean_mood": sum(s.moods) / len(s.moods) if s.moods else None,
                "belonging": (s.survey or {}).get("belonging"),
                "return_likelihood": (s.survey or {}).get("return_likelihood"),
                "survey_reason": (s.survey or {}).get("reason"),
                "fallback_decisions": s.fallbacks,
            })
        return rows


def _fmt_event(ev: dict) -> str:
    k, t = ev["kind"], ev["clock"]
    if k == "arrive":
        return f"[{t}] → {ev['who']} arrives"
    if k == "leave":
        why = f" — {ev['thought']}" if ev.get("thought") else ""
        return f"[{t}] ← {ev['who']} leaves after {ev['minutes']} min ({ev['reason']}){why}"
    if k == "talk":
        return f"[{t}] 💬 {ev['who']} → {ev['to']}: \"{ev['text']}\""
    if k in ("barista_greet", "barista_intro"):
        return f"[{t}] ☕ Riley → {ev['to']}: \"{ev['text']}\""
    if k == "phone":
        return f"[{t}] 📱 {ev['who']} is on their phone" + (f" — {ev['thought']}" if ev.get("thought") else "")
    return f"[{t}] · {ev['who']} keeps to themselves" + (f" — {ev['thought']}" if ev.get("thought") else "")
