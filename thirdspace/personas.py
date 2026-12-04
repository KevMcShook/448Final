"""Patron personas: the attributes that drive behavior in the third space."""
from __future__ import annotations

import random
from dataclasses import asdict, dataclass, field, replace

NAMES = [
    "Maya", "Leo", "Priya", "Sam", "Jordan", "Elena", "Marcus", "Aiko", "Noah",
    "Fatima", "Diego", "Grace", "Omar", "Hannah", "Wei", "Tess", "Andre", "Lucia",
    "Ravi", "Nora", "Kofi", "Ines", "Ben", "Zara",
]
OCCUPATIONS = [
    "graduate student", "nurse", "software developer", "retired teacher",
    "freelance graphic designer", "high-school senior", "accountant", "line cook",
    "remote customer-support rep", "painter", "electrician", "new parent on leave",
    "job seeker between jobs", "musician", "small-business owner", "librarian",
]
INTERESTS = [
    "indie music", "basketball", "cooking", "video games", "gardening", "local politics",
    "film", "hiking", "tech startups", "poetry", "soccer", "anime", "history",
    "fashion", "astronomy", "board games", "photography", "true-crime podcasts",
]
GOALS = {
    "work": "to get some work or studying done on your laptop",
    "meet": "to meet new people and feel less isolated",
    "relax": "to relax with a coffee and a book",
    "kill_time": "to kill time between other obligations",
    "regular": "because it's part of your routine; you like being a regular somewhere",
}
GOAL_WEIGHTS = {"work": 0.3, "meet": 0.15, "relax": 0.25, "kill_time": 0.15, "regular": 0.15}


@dataclass
class Persona:
    pid: str
    name: str
    age: int
    occupation: str
    social_media_hours: float  # hours per day
    num_friends: int  # close friends
    extraversion: float  # 0..1
    loneliness: float  # 0..1
    free_time_hours: float  # typical free hours on a given day
    goal: str  # key of GOALS
    interests: list[str] = field(default_factory=list)

    # ---- natural-language rendering used in agent prompts ----
    def extraversion_text(self) -> str:
        if self.extraversion < 0.33:
            return "You are introverted: socializing drains you and you rarely start conversations with strangers."
        if self.extraversion < 0.66:
            return "You are somewhere between introvert and extravert: you enjoy a good conversation but also value time alone."
        return "You are extraverted: being around people energizes you and you easily strike up conversations."

    def social_media_text(self) -> str:
        h = self.social_media_hours
        base = f"You spend about {h:.1f} hours a day on social media"
        if h >= 5:
            return base + "; scrolling is your default way to fill any quiet moment and you often feel the pull of your phone."
        if h >= 2.5:
            return base + "; you check your phone fairly often."
        return base + "; you rarely feel the need to check your phone."

    def friends_text(self) -> str:
        n = self.num_friends
        s = f"You have {n} close friend{'s' if n != 1 else ''}"
        if n <= 1:
            return s + " and often wish you had more people to talk to."
        if n >= 7:
            return s + " and a busy social life."
        return s + "."

    def loneliness_text(self) -> str:
        if self.loneliness > 0.6:
            return "Lately you have been feeling quite lonely."
        if self.loneliness < 0.3:
            return "You rarely feel lonely."
        return "You sometimes feel lonely."

    def profile_text(self) -> str:
        return "\n".join([
            f"- {self.age}-year-old {self.occupation}. Interests: {', '.join(self.interests)}.",
            f"- {self.extraversion_text()}",
            f"- {self.social_media_text()}",
            f"- {self.friends_text()}",
            f"- {self.loneliness_text()}",
            f"- You come to the café {GOALS[self.goal]}.",
        ])

    def to_row(self) -> dict:
        d = asdict(self)
        d["interests"] = ";".join(self.interests)
        return d


def _clip(x: float, lo: float, hi: float) -> float:
    return max(lo, min(hi, x))


def generate_population(n: int, seed: int = 0) -> list[Persona]:
    """Sample a heterogeneous population. Loneliness is correlated with the other
    attributes (fewer friends, more social media, more introversion -> lonelier),
    in the direction reported in the survey literature."""
    if n > len(NAMES):
        raise ValueError(f"at most {len(NAMES)} patrons supported")
    rng = random.Random(seed)
    names = rng.sample(NAMES, n)
    goals = list(GOAL_WEIGHTS)
    people = []
    for i, name in enumerate(names):
        sm = round(_clip(rng.gammavariate(2.0, 1.4), 0.3, 9.0), 1)
        friends = int(_clip(round(rng.gauss(4, 3)), 0, 14))
        extr = round(rng.betavariate(2, 2), 2)
        lonely = _clip(0.55 - 0.05 * friends + 0.05 * (sm - 2.8) - 0.2 * (extr - 0.5) + rng.gauss(0, 0.1), 0.02, 0.98)
        people.append(Persona(
            pid=f"p{i:02d}",
            name=name,
            age=rng.randint(17, 72),
            occupation=rng.choice(OCCUPATIONS),
            social_media_hours=sm,
            num_friends=friends,
            extraversion=extr,
            loneliness=round(lonely, 2),
            free_time_hours=round(rng.uniform(0.75, 3.0), 2),
            goal=rng.choices(goals, weights=[GOAL_WEIGHTS[g] for g in goals])[0],
            interests=rng.sample(INTERESTS, 3),
        ))
    return people


def with_overrides(people: list[Persona], **attrs) -> list[Persona]:
    """Counterfactual copy of a population with some attributes fixed (e.g. social_media_hours=6)."""
    return [replace(p, **attrs) for p in people]
