# The Commons: a multi-agent simulation of a third space

CMPSC 448 final project. Multiple LLM agents role-play patrons of a neighborhood café (a "third space":
neither home nor work) plus an optional barista/host agent. Each patron has measurable attributes
(**daily social-media hours, number of close friends**, extraversion, loneliness, free time, reason for
visiting, interests). We vary those attributes and the environment, then measure **how patrons interact
and how long they stay**.

## Why multi-agent?

Whether someone stays at a café depends on *other people*: whether anyone talks to them, whether that
person replies, and whether the room feels social or full of phones. Those outcomes come from the
interactions themselves, so a single model answering "how long would a person with 6 h of social media
stay?" can't capture them. Each patron here is an independent agent with private attributes and memory.
Agents see only what is visible (who is present, what they are doing, a visible interest cue) and
communicate only through actions in the environment.

## Architecture

```
                ┌──────────────────────── Cafe environment (simulation.py) ────────────────────────┐
                │  10-min ticks · arrivals · free-time limits · message routing · logging         │
                │                                                                                  │
 Persona ──►  Patron agent ×N ──(talk / phone / solo / leave + mood)──►  resolve actions           │
 attributes     ▲   partial observation: room, inbox, streaks, memory          │                   │
                │                                                              ▼                   │
                │          Barista agent (optional) ──(greet / introduce)──►  inboxes next tick    │
                │                                                                                  │
                └── on leave: Exit-survey (belonging 1-7, return-likelihood 1-7) ──────────────────┘
```

- **Patron agents** (`agents.py: patron_system`, `Observation.render`): the persona is turned into
  natural-language traits. Each tick the agent returns structured JSON: `thought`, `mood (1-5)`,
  `action ∈ {talk, phone, solo, leave}`, `target`, `utterance`.
- **Barista agent** (`BARISTA_SYSTEM`): watches the room and can greet one patron or introduce two
  patrons whose visible cues suggest a shared interest. This is the intervention being tested.
- **Environment** (`simulation.py`): all agents act at the same time each tick. Speech is delivered to
  the target's inbox and memory on the next tick, so a reply takes one tick (10 minutes). The environment
  enforces free-time limits and closing time, and gives the exit survey to each patron who leaves.
- **Rule-based baseline** (`agents.py: RulePolicy`): a classic agent-based model with the same
  interface, where each attribute enters a hand-tuned logistic probability. It's the "human-designed
  workflow" comparison the assignment asks for.
- **Robustness**: structured JSON output, schema validation, one retry, and a logged fallback to `solo`
  when a call fails, so a bad response never crashes a run.

## Experimental design

| Condition | Manipulation |
|---|---|
| baseline | natural attribute variation |
| low_social_media / high_social_media | everyone set to 0.5 h / 7 h per day |
| few_friends / many_friends | everyone set to 1 / 9 close friends |
| barista_host | barista agent on |
| high_sm+barista | 7 h social media + barista |

Each replicate uses **the same personas and seeds in every condition**, so effects are estimated as
paired, within-persona differences (a counterfactual design). Outcomes: dwell time (Kaplan–Meier survival,
since closing time censors some stays), talk acts, distinct and reciprocal conversation partners,
phone share, mean mood, exit-survey belonging and return likelihood. In the baseline condition we also
regress outcomes on all attributes together.

## Live demo (for the TA)

Make the terminal window large (at least 140×40) before starting.

```bash
.venv/bin/python live.py                                 # 6 LLM patron agents + barista host, live
.venv/bin/python live.py --condition high_social_media   # same people, everyone on 7 h/day of social media
.venv/bin/python live.py --rule                          # rule-based baseline, instant, no API
```

1. **Roster screen.** Each row is a separate agent with its own social-media hours, friend count,
   extraversion and loneliness. Press Enter to open the café.
2. **Agents in the room.** A yellow `⠋ deciding…` spinner means that agent's LLM call is in flight. All
   agents decide at the same time each 10-minute tick and can't see each other's thoughts.
3. **Live conversation.** Agents only interact through actions in the environment; a line someone says
   reaches the other agent on the next tick. Riley, the barista agent, greets people and introduces
   strangers who share a visible interest.
4. **Inside their heads.** Each agent's private reasoning, such as "my phone buzzed and scrolling is the
   easy pull", shows how its attributes drive its choices.
5. **When they leave**, each agent fills in an exit survey (belonging and return likelihood), shown as ★ n/7.

A full session takes about 3–5 minutes with 6 agents. For a shorter demo use `--n 4`; to slow it down use
`--tick-delay 1.5`.

**Offline backup** (no network needed): replay a recorded session in the same dashboard.

```bash
.venv/bin/python live.py --replay results/llm_events.json --patrons results/llm_patrons.csv --session barista_host:0
```

Every live run is saved to `results/live_<time>_*`. Run `python export_viewer.py` to add it to the
browser viewer (`viewer/index.html`).

## Running

```bash
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
# credentials: ANTHROPIC_API_KEY (and optionally ANTHROPIC_BASE_URL / ANTHROPIC_MODEL)
.venv/bin/python run.py demo --n 6 --condition barista_host   # live transcript (good for the TA demo)
.venv/bin/python run.py rule --reps 30                        # rule baseline (no API calls)
.venv/bin/python run.py experiment --reps 3                   # full LLM experiment -> results/
.venv/bin/python analyze.py                                   # tables.md + figures/
```

The model defaults to `$ANTHROPIC_MODEL`, or `claude-opus-5-5` if that isn't set.
