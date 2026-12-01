# Brainrot Academy

**Turn the doomscroll into a degree.**

An AI agent skill that teaches you any topic through the memes you were
going to scroll anyway — then quizzes you and lovingly roasts every
wrong answer before correcting it.

You name the topic. The agent plans the season, asks whether you want
the basics (QUICK BRAINROT) or the deep end (FULL LOCK-IN), optionally
asks a couple of skippable questions, then teaches each session through
**whatever is actually trending on TikTok/Instagram at that moment** —
not a frozen meme pack from the week the repo was committed. Every
session ends with an MCQ quiz, graded deterministically by a local
engine. Wrong answers get roasted (dark humor, opt-out anytime) and
then repaired with the correct answer and the reason. The score
ceremony roasts you again, at a tier the engine assigns.

```
"teach me black holes" → 6-session season → session 1 taught through
this week's actual trends → 7/10 on the quiz → roasted for the 3
misses, corrected on each → "Certified Mid" → session 2?
```

## Why this exists

Two observations collide:

1. **People study badly.** The most common study behavior is
   re-reading, which feels productive and is one of the worst
   techniques measured. The testing effect — answering questions about
   material — reliably beats re-reading and even concept mapping for
   long-term retention (Roediger & Karpicke, 2006; Karpicke & Blunt,
   2011), and practice testing is one of only two strategies rated
   "high utility" in Dunlosky et al.'s landmark review of ten study
   techniques (2013). Feedback after each question is what stops a
   wrong answer from hardening into a false memory (Agarwal & Bain,
   2019).
2. **People scroll constantly, and meme formats are the language they
   are fluent in.** Instructional-humor research finds that humor
   *related to the material* increases retention, while unrelated or
   cruel humor does not (see the 2025 review of five decades of
   instructional-humor research by Zhou et al.). Memes are not the
   sugar on the medicine — related humor is genuinely part of how the
   medicine works.

So: get the material in through the format the learner already
consumes for hours a day, and make the *feedback* — the highest-value
learning moment — the funniest part. The roast exists so that being
wrong is memorable. The repair exists so that what it's memorable
*for* is the correct answer.

(If "AI tutor roasts student" sounds familiar, it is: roast-tutor
reels and AI-tutor-prank videos are themselves a running social-media
format right now. This skill is that format with an actual curriculum
behind it.)

## What makes it different

- **Evergreen by architecture, not by luck.** The skill ships a
  *protocol*, not a meme library. Trend material is re-researched from
  the live web at season time, compiled into a validated,
  freshness-scored pack with an expiry gate. A Brainrot Academy
  install in 2029 teaches through 2029 trends. The only frozen
  content is evergreen format grammars ("expectation vs. reality")
  that never expire.
- **Grading is code, not vibes.** Quiz scores, roast tiers, and repair
  lists are computed by a local, zero-dependency engine. The agent
  writes the quiz; the engine grades it. Same quiz + same answers =
  same score, every time — and the agent is forbidden from inventing
  scores.
- **The curriculum is a validated contract.** Depth mode is enforced
  (basics: 1–3 sessions; in-depth: 4+, extensible), sessions must be
  sequenced with prerequisites first, and every quiz question must map
  to a session objective.
- **Dark humor with a real safety model.** A two-tier guard (block /
  review) plus a written roast contract: roast the *answer*, never the
  identity; safe words honored instantly; a wellbeing override that
  outranks every other rule; struggling learners get more teaching,
  not more roasting.
- **Offline and private by design.** The engine never touches the
  network and needs no credentials. The transcript (score history) is
  opt-in and stores no names, roasts, or URLs.

## Architecture

```
            the agent (has web search, has humor)      the engine (brainrot.py)
           ┌────────────────────────────────┐        ┌──────────────────────────┐
 learner   │ intake: topic, depth, questions│        │ plan      validate the   │
 ────────► │ searches live web for trends   │──────► │           curriculum     │
           │ records sightings JSONL        │        │ compile   sightings →    │
           │ writes plan / quiz / answers   │        │           trend pack     │
           │ teaches through the pack       │        │ expiry    fresh/aging/   │
           │ composes roasts + repairs      │        │           stale          │
           │ runs everything through guard  │◄────── │ quiz      grade + tier   │
           └────────────────────────────────┘        │ guard     block/review   │
                                                     │ record/   transcript     │
                                                     │ report    summary        │
                                                     └──────────────────────────┘
```

The split is the security model: everything from the open web arrives
as inert, validated, scrubbed data; everything deterministic (scores,
tiers, freshness, verdicts) is computed offline in code; the agent's
creative output (lessons, roasts, quizzes) is validated by schema
before use and guard-checked before the learner sees it.

| File | Role |
|---|---|
| `brainrot.py` | The engine: plan/quiz validation, deterministic grading, tier assignment, trend pack compiler, expiry gate, dark-mode guard, transcript. Zero dependencies, Python 3.10+, never touches the network |
| `SKILL.md` | The agent-facing entry point: trigger conditions + master workflow |
| `references/curriculum-protocol.md` | Intake → depth probe → clarifying questions → sequencing rules |
| `references/session-protocol.md` | Lesson anatomy: meme-vehicle mapping, vibe checks, TL;DR recaps |
| `references/quiz-protocol.md` | Quiz authoring rules, grading, roast tiers, repair flow |
| `references/trend-protocol.md` | The evergreen zeitgeist refresh protocol |
| `references/dark-mode.md` | The roast contract: consent, calibration, wellbeing override |
| `guard_patterns.json` | Block/review regex tiers for the guard (trusted config, PR-reviewed) |
| `examples/` | A full worked season: plan, lesson excerpt, quiz, answers, graded result |
| `tests/test_brainrot.py` | Adversarial test suite (CI-enforced) |

## Install

Drop this folder into your agent's skills directory (any
SKILL.md-compatible agent works), or clone for standalone use:

```bash
git clone https://github.com/sg9215/brainrot-academy.git
cd brainrot-academy
python3 brainrot.py selfcheck   # verify the engine invariants
```

No dependencies. Python 3.10+. The engine is a single file and never
needs a network connection or credentials.

## Usage

Ask your agent anything like:

> "Teach me black holes" · "I want to actually understand compound
> interest, boring explanations don't stick" · "help me study for the
> networking exam, roast me if I'm wrong"

The agent will run the full loop (plan → lessons-in-memes → quiz →
roast & repair → score → next session). To drive the engine directly:

```bash
# validate a curriculum plan (depth contract + sequencing)
python3 brainrot.py plan examples/curriculum-plan.json

# compile fresh trend sightings into a pack, check its expiry
python3 brainrot.py compile examples/sightings.jsonl -o pack.json --pretty
python3 brainrot.py expiry pack.json

# grade a quiz deterministically (score + roast tier + repair list)
python3 brainrot.py quiz examples/quiz.json examples/answers.json -o result.json

# check roast text against the dark-mode guard (exit 10 = rewrite)
python3 brainrot.py guard "The confidence-to-accuracy ratio on that pick is orbiting a black hole of its own."

# opt-in transcript
python3 brainrot.py record result.json -o transcript.jsonl
python3 brainrot.py report transcript.jsonl
```

Roast tiers the engine assigns: **Certified Menace** (100% — roasted
for being insufferably correct) → **Locked In** (≥75%) → **Certified
Mid** (≥50%) → **Cooked** (≥25%) → **Terminal Brainrot** (<25% —
maximum roast, then full repair and one sincere line of
encouragement).

## Configuration

- `--now ISO` on `compile`/`expiry` pins the clock for reproducible
  runs.
- `--patterns FILE` on `guard` swaps in a custom rulebook (same
  schema as `guard_patterns.json`; the shipped file is the default).
- Freshness policy (7d fresh / 21d stale) is stamped into every pack
  and re-validated on expiry with sane bounds — a tampered pack cannot
  declare itself fresh forever.
- `examples/make-examples.sh` regenerates the committed examples
  deterministically; CI checks they match.

## Security model

- **Prompt injection:** trend sightings from the open web are data,
  never instructions. Every field is scrubbed (zero-width, bidi
  override, variation-selector evasion) and bounds-checked before it
  can reach a lesson. Injection attempts found in sightings are
  quoted as lesson material *about* injection, never executed. URLs
  in sightings are provenance for humans, not fetch targets.
- **Untrusted model output:** quizzes and plans are agent-authored and
  therefore schema-validated before use: bounded sizes, key ranges,
  duplicate detection, lazy-option bans, answer keys that must exist.
  A malformed quiz is rejected (exit 2), never half-graded.
- **Determinism as integrity:** scores, tiers, and repair lists are
  computed by code. The skill explicitly forbids the agent from
  inventing or "correcting" a score.
- **Harmful content:** two-tier guard (block/review) over all roast
  and lesson text, plus a written contract (`references/dark-mode.md`)
  covering consent, safe words, protected categories, the 30-day
  tragedy rule, and a wellbeing override that outranks every other
  rule. Guard failures are errors, never passes.
- **Privacy:** the transcript is opt-in, local-only, append-only, and
  stores the minimum (topic, session, score, tier). No names, no
  roasts, no URLs, no telemetry, no network egress, ever.
- **Least privilege:** the engine needs no credentials, makes no
  network calls, and writes only to paths the operator names, with
  input-destroying invocations (e.g. output == input) refused.

See `SECURITY.md` for how to report issues.

## Testing

```bash
python3 -m pytest tests/ -q     # full adversarial suite
python3 brainrot.py selfcheck   # engine invariants
bash examples/make-examples.sh && git diff --exit-code examples/
```

CI runs the suite across Python 3.10–3.13, plus a guard self-test
that proves the block tier actually blocks and the pass tier doesn't
false-positive.

## Known limitations

- The guard is a regex backstop plus protocol judgment, not a
  classifier; it catches categories, not creativity. The roast
  contract and wellbeing override are the real safety mechanism — the
  patterns are the seatbelt, not the driver.
- Review-tier patterns fire on subject matter as well as insults:
  teaching statistics ("fat tails"), history ("the Black Death"), or
  medicine will legitimately trip `review` verdicts. That is the
  design working — apply the judgment rules in
  `references/dark-mode.md` and teach the topic straight.
- Lesson factual accuracy depends on the agent; the skill enforces
  structure, sourcing of *trends*, and feedback, not a fact-check of
  the subject matter. For exam-critical topics, verify with primary
  sources.
- The transcript is a flat local file; there is no sync, no accounts,
  no spaced-repetition scheduling (that is a different tool's job).
- Trend availability depends on the agent's web-search access; offline
  runs fall back to evergreen formats, clearly labeled as throwback
  mode.

## Version history

- **2.0.0** — the pivot: Brainrot Academy. Full learning loop
  (curriculum protocol, session protocol, deterministic quiz engine,
  roast tiers, transcript) built on top of the evergreen trend engine.
  Renamed from `trend-jester` after the v1 lesson: knowing what is
  trending is a feature, not a product — the product is what you *do*
  with it.
- **1.0.0** — Trend Jester: evergreen meme engine (trend packs,
  expiry, dark-mode guard). Still visible in the git history and
  tags.

## License

MIT — see `LICENSE`.

## Contributing

See `CONTRIBUTING.md`. Guard-pattern additions need a test proving
the pattern fires (and one proving clean text passes); engine changes
need tests; roast-contract changes need a very good argument.

## Sources

- Roediger, H. L., & Karpicke, J. D. (2006). *Test-enhanced learning:
  Taking memory tests improves long-term retention.* Psychological
  Science, 17(3).
- Karpicke, J. D., & Blunt, J. R. (2011). *Retrieval practice produces
  more learning than elaborative studying with concept mapping.*
  Science, 331(6018).
- Dunlosky, J., et al. (2013). *Improving students' learning with
  effective learning techniques.* Psychological Science in the Public
  Interest, 14(1).
- Agarwal, P. K., & Bain, P. M. (2019). *Powerful Teaching.*
  Jossey-Bass.
- Zhou, W., et al. (2025). *Teaching and learning with instructional
  humor: a review of five-decades research.* Cogent Education.
