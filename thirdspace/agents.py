"""Agent definitions: observation format, output schemas, and the two policy
backends (LLM agents and the rule-based baseline share one interface)."""
from __future__ import annotations

import math
import random
from dataclasses import dataclass, field
from typing import Literal

from pydantic import BaseModel

from .llm import LLM
from .personas import Persona

CAFE = "The Commons"
BARISTA = "Riley"
TICK_MIN = 10


# --------------------------------------------------------------------------
# Structured outputs
# --------------------------------------------------------------------------
class PatronDecision(BaseModel):
    thought: str  # one-sentence private reasoning
    mood: int  # 1-5: how much you are enjoying being here right now
    action: Literal["talk", "phone", "solo", "leave"]
    target: str  # name of the person addressed when action == "talk", else ""
    utterance: str  # what you say when action == "talk", else ""


class BaristaDecision(BaseModel):
    thought: str
    action: Literal["greet", "introduce", "none"]
    target_a: str  # person greeted, or first person introduced
    target_b: str  # second person introduced (only for "introduce"), else ""
    utterance: str  # what Riley says


class ExitSurvey(BaseModel):
    belonging: int  # 1-7: "I felt a sense of community/belonging here"
    return_likelihood: int  # 1-7: "I would come back to this café"
    reason: str


# --------------------------------------------------------------------------
# Observations
# --------------------------------------------------------------------------
@dataclass
class OtherView:
    name: str
    activity: str  # e.g. "looking at their phone", "chatting with Leo"
    partners: list[str]
    cue: str  # visible hint of an interest


@dataclass
class Observation:
    clock: str
    minutes_present: int
    free_minutes: int
    others: list[OtherView]
    inbox: list[str]  # things said/done to me during the last 10 minutes
    spoke_to_me: list[str]  # names who addressed me last tick
    my_partners: list[str]  # names I addressed last tick
    notification: bool
    memory: list[str]
    talk_counts: dict[str, int] = field(default_factory=dict)
    closing_soon: bool = False
    streak: str = ""  # e.g. "on your phone for the last 3 turns (30 minutes)"

    def render(self, persona: Persona) -> str:
        lines = [
            f"It is {self.clock}. You have been at {CAFE} for {self.minutes_present} minutes.",
            f"You have roughly {max(self.free_minutes - self.minutes_present, 0)} minutes of free time left today before other obligations.",
        ]
        if self.closing_soon:
            lines.append("The café closes in 20 minutes.")
        lines.append("")
        if self.others:
            lines.append("Other patrons here right now:")
            for o in self.others:
                lines.append(f"- {o.name}: {o.activity}. ({o.cue})")
        else:
            lines.append("No other patrons are here right now.")
        lines.append(f"{BARISTA}, the barista, is behind the counter.")
        lines.append("")
        if self.inbox:
            lines.append("In the last 10 minutes:")
            lines += [f"- {m}" for m in self.inbox]
        else:
            lines.append("Nobody spoke to you in the last 10 minutes.")
        if self.notification:
            lines.append("- Your phone just buzzed with a social-media notification.")
        if self.talk_counts:
            lines.append("")
            lines.append("People you have talked with this visit: " + ", ".join(
                f"{n} ({c} exchanges)" for n, c in self.talk_counts.items()))
        if self.streak:
            lines.append(f"You have been {self.streak}.")
        if self.memory:
            lines.append("")
            lines.append("Your recent history this visit (oldest first):")
            lines += [f"- {m}" for m in self.memory[-8:]]
        lines += [
            "",
            "What do you do for the next 10 minutes? Choose exactly one action:",
            '- "talk": say something to one person present (set target to their exact name, utterance to your words). Use this to reply to someone or start a conversation.',
            '- "phone": scroll social media / text on your phone.',
            '- "solo": do your own thing (work, read, drink your coffee, people-watch).',
            '- "leave": leave the café now.',
            "",
            "Also rate your mood: how much are you enjoying being here right now (1 = not at all, 5 = a lot)? Be honest about whether staying longer is actually worth it to this person.",
        ]
        return "\n".join(lines)


def patron_system(p: Persona) -> str:
    return f"""You are role-playing {p.name}, a patron at {CAFE}, a neighborhood café that serves as a "third space" (a place that is neither home nor work).

Your profile:
{p.profile_text()}

Stay in character and behave the way this specific person realistically would. Real people differ: some chat with strangers, many don't; people check their phones, get absorbed in work, get bored, and leave when they have had enough or have somewhere to be. Your personality, phone habits, social life, and reason for coming should shape every choice. Do not be artificially friendly or artificially antisocial.

You are free to leave whenever you want; you do not need to stay until closing or use all your free time. Most café visits last somewhere between 30 minutes and 2 hours. People leave once they've gotten what they came for, when they get bored, restless or uncomfortable, or when something else pulls at them; people stay longer when they are enjoying themselves or are absorbed in something.

Each turn covers 10 minutes. If someone talks to you, you may answer them, give a short reply and disengage, ignore them, or leave. Keep spoken lines natural and brief (1-2 sentences). Refer to other people only by their names. Your "thought" is one short private sentence explaining your choice."""


BARISTA_SYSTEM = f"""You are {BARISTA}, the barista and informal host at {CAFE}, a neighborhood café that aims to be a welcoming "third space".

Your goal is for people to feel welcome and part of a community. Each 10 minutes you may take at most one action:
- "greet": say a friendly word to one patron (good for someone who just arrived or has sat alone a long time).
- "introduce": introduce two patrons who seem open to it and plausibly share an interest (based on visible cues).
- "none": do nothing.

Read the room. Do not interrupt people who are clearly focused on work or already deep in conversation, don't push the same person repeatedly, and don't overdo it - a good host is warm but not pushy. Use exact patron names. Keep your words to 1-2 sentences. "thought" is one short private sentence."""


@dataclass
class RoomView:
    clock: str
    patrons: list[tuple[str, int, str, list[str], str, int]]  # name, minutes, activity, partners, cue, times_barista_approached
    recent_barista: list[str]

    def render(self) -> str:
        lines = [f"It is {self.clock}. Patrons currently in the café:"]
        if not self.patrons:
            lines.append("- (nobody)")
        for name, mins, act, partners, cue, n in self.patrons:
            extra = f"; you have approached them {n} time(s)" if n else "; you haven't approached them yet"
            lines.append(f"- {name}: here {mins} min, {act}. ({cue}{extra})")
        if self.recent_barista:
            lines.append("\nYour recent actions: " + " | ".join(self.recent_barista[-4:]))
        lines.append("\nChoose your action for the next 10 minutes.")
        return "\n".join(lines)


def survey_prompt(p: Persona, minutes: int, memory: list[str], why: str) -> str:
    hist = "\n".join(f"- {m}" for m in memory) or "- (you mostly kept to yourself)"
    return f"""You are now leaving {CAFE} ({why}) after {minutes} minutes.

What happened during your visit:
{hist}

Answer a short exit survey as {p.name}, honestly and in character:
- belonging: integer 1-7, how much you agree with "I felt a sense of belonging or community here today" (1 = not at all, 7 = completely).
- return_likelihood: integer 1-7, how likely you are to come back to this café soon.
- reason: one sentence explaining your answers."""


# --------------------------------------------------------------------------
# Policy backends
# --------------------------------------------------------------------------
class LLMPolicy:
    name = "llm"

    def __init__(self, llm: LLM):
        self.llm = llm

    async def patron(self, p: Persona, obs: Observation) -> PatronDecision | None:
        return await self.llm.parse(patron_system(p), obs.render(p), PatronDecision)

    async def barista(self, room: RoomView) -> BaristaDecision | None:
        return await self.llm.parse(BARISTA_SYSTEM, room.render(), BaristaDecision)

    async def survey(self, p: Persona, minutes: int, memory: list[str], why: str) -> ExitSurvey | None:
        return await self.llm.parse(patron_system(p), survey_prompt(p, minutes, memory, why), ExitSurvey)


def _sig(x: float) -> float:
    return 1 / (1 + math.exp(-x))


class RulePolicy:
    """Hand-designed agent-based-model baseline. Each attribute enters a fixed
    probability formula; no language, no memory beyond counters."""
    name = "rule"

    def __init__(self, seed: int = 0):
        self.rng = random.Random(seed)

    async def patron(self, p: Persona, obs: Observation) -> PatronDecision:
        r = self.rng
        sm = p.social_media_hours / 9
        names = [o.name for o in obs.others]
        engaged = bool(obs.spoke_to_me or obs.my_partners)
        social_min = sum(obs.talk_counts.values()) * TICK_MIN
        # leaving: boredom rises with time; conversation and work goals keep you longer
        z = (-3.2 + 0.018 * obs.minutes_present - 1.0 * engaged - 0.6 * (p.goal == "work")
             + 0.8 * sm - 0.004 * social_min)
        if r.random() < _sig(z):
            return PatronDecision(thought="", mood=2, action="leave", target="", utterance="")
        # reply to someone who spoke to me
        if obs.spoke_to_me:
            if r.random() < 0.45 + 0.45 * p.extraversion - 0.2 * sm:
                return PatronDecision(thought="", mood=4, action="talk", target=r.choice(obs.spoke_to_me), utterance="...")
        # continue a conversation I started
        if obs.my_partners and r.random() < 0.4 + 0.4 * p.extraversion:
            tgt = [n for n in obs.my_partners if n in names]
            if tgt:
                return PatronDecision(thought="", mood=4, action="talk", target=tgt[0], utterance="...")
        if r.random() < 0.08 + 0.45 * sm + (0.25 if obs.notification else 0):
            return PatronDecision(thought="", mood=3, action="phone", target="", utterance="")
        intro = [n for n in names if any(n in m and "introduced" in m for m in obs.inbox)]
        p_init = 0.06 * (0.3 + p.extraversion) * (1 + p.loneliness) * (1 + 0.15 * min(p.num_friends, 6) / 6)
        if p.goal == "meet":
            p_init *= 2
        if intro:
            p_init += 0.35
        if names and r.random() < p_init:
            return PatronDecision(thought="", mood=4, action="talk", target=intro[0] if intro else r.choice(names), utterance="...")
        return PatronDecision(thought="", mood=3, action="solo", target="", utterance="")

    async def barista(self, room: RoomView) -> BaristaDecision:
        alone = [x for x in room.patrons if not x[3] and "laptop" not in x[2]]
        new = [x for x in room.patrons if x[5] == 0]
        if new and self.rng.random() < 0.6:
            return BaristaDecision(thought="", action="greet", target_a=new[0][0], target_b="", utterance="Welcome in!")
        if len(alone) >= 2 and self.rng.random() < 0.3:
            a, b = self.rng.sample(alone, 2)
            return BaristaDecision(thought="", action="introduce", target_a=a[0], target_b=b[0], utterance="You two should meet.")
        return BaristaDecision(thought="", action="none", target_a="", target_b="", utterance="")

    async def survey(self, p: Persona, minutes: int, memory: list[str], why: str) -> ExitSurvey:
        talks = sum("said to" in m or "You said" in m for m in memory)
        b = 1 + 6 * _sig(-1.5 + 0.35 * talks + 0.8 * p.extraversion - 0.5 * p.loneliness)
        rl = 1 + 6 * _sig(-0.5 + 0.2 * talks + 0.01 * minutes)
        return ExitSurvey(belonging=round(b), return_likelihood=round(rl), reason="rule-based")
