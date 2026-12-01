# Trend Jester 🃏📈

[![CI](https://github.com/sg9215/trend-jester/actions/workflows/ci.yml/badge.svg)](https://github.com/sg9215/trend-jester/actions/workflows/ci.yml)
![Python](https://img.shields.io/badge/python-3.10%20%7C%203.11%20%7C%203.12%20%7C%203.13-blue)
![Dependencies](https://img.shields.io/badge/dependencies-0-success)
![Engine network](https://img.shields.io/badge/engine%20network-none-success)
[![License: MIT](https://img.shields.io/badge/license-MIT-green.svg)](LICENSE)

**Memes that never go stale - because the skill re-researches what is funny
every time it runs.**

Trend Jester turns an AI agent into a comedian with a research department.
Instead of shipping a frozen meme library (dated the week it was
committed), the skill ships a **protocol**: the agent searches the live web
for what is trending *right now*, records structured "sightings", and an
offline engine compiles them into a validated, freshness-scored **trend
pack**. Jokes are then built by mapping that pack onto evergreen comedy
frameworks and meme format grammars - and every output carries a
provenance stamp with the pack's `as_of` date.

> The committed demo pack (captured 2026-12-01), passing the full pipeline:
>
> ```
> $ python3 trendjester.py compile examples/sightings.jsonl -o /tmp/pack.json --pretty --now 2026-12-01T00:00:00+00:00
> trendjester: compiled 6 trends (6 distinct names, 0 lines skipped) -> /tmp/pack.json
>
> $ python3 -c "import json; [print(f\"{t['name']:38s} {t['status']:9s} {t['recency_score']}\") for t in json.load(open('/tmp/pack.json'))['trends']]"
> Grr Mondays                            confirmed 100
> Meme of the Month vote                 emerging  100
> Remember November 2026 Is Coming       emerging  100
> Trending TikTok sounds chart           emerging  100
> 2026 will be my year                   emerging  95
> December is loading                    emerging  95
>
> $ python3 trendjester.py expiry examples/trend-pack.json --now 2026-12-01T00:00:00+00:00
> {"status": "fresh", "age_days": 0.0, "as_of": "2026-12-01", "stale_after_days": 21}
> ```
>
> (The `--now` pin makes the transcript exactly reproducible; without it,
> scores drift a hair as the day ages - which is the freshness system
> doing its job. Try `expiry examples/trend-pack.json --now 2027-01-01`
> to watch the pack report `stale` and exit 5.)

## The problem

Every existing agent-meme skill is a time capsule:

- Template libraries and "classic joke" packs that were funny the week
  they were committed and cringe a month later.
- Skills that depend on external meme-image APIs (availability, rate
  limits, ToS, and someone else's uptime).
- Humor with no safety layer at all - dark mode is either missing or a
  liability.

Internet comedy has a **half-life measured in days**. A skill that wants
to be funny in December cannot rely on what was funny in June.

## What makes it different

| Static meme skills | Trend Jester |
|---|---|
| Frozen template list, stale on arrival | Zeitgeist Refresh Protocol: re-search the live web every run |
| "Trust me, this is trending" | Sightings carry source URLs + capture dates; 2 independent hosts upgrade a trend to `confirmed` |
| No concept of staleness | `expiry` command: fresh (<=7d) / aging (<=21d) / stale - a stale pack may never be presented as current |
| Dark humor: YOLO | Two-tier `guard`: mechanical hard bans (block) + judgment-call topics (review), plus the punch-up rulebook |
| Meme images bundled (copyright risk) | Text-only: references trends by name and links sources; ships no copyrighted images or audio |
| Often needs an API key | Zero dependencies, zero credentials, engine never touches the network |

Research grounding: existing approaches at time of design include
[createa-meme-skill](https://github.com/RiskAverseTech/createa-meme-skill)
(API-backed meme image generation),
[awesome-meme](https://github.com/edwinjhlee/awesome-meme) (curated static
packs), [meme-factory](https://github.com/softaworks/agent-toolkit/blob/main/skills/meme-factory/README.md)
(memegen.link templates) and
[punderstruck](https://github.com/alexgreensh/punderstruck) (pun theory).
All are static generators or API clients; none refresh their trend
knowledge at run time, track pack freshness, or gate dark humor. That gap
is this skill.

## Architecture

```
        live web (agent's own search tool)            offline engine
  ┌────────────────────────────────────────┐   ┌──────────────────────────┐
  │  "biggest memes {Month} {Year}"        │   │ trendjester.py           │
  │  "TikTok trends this week"             ───▶│  compile  → trend pack   │
  │  sightings.jsonl (structured data)     │   │  expiry   → fresh?      │
  └────────────────────────────────────────┘   │  guard    → safe?       │
                                               └───────────┬──────────────┘
   references/ (evergreen comedy theory)                   │
   ├── trend-protocol.md   search + honesty rules           ▼
   ├── humor-frameworks.md 8 comedic structures        funny, dated,
   ├── meme-formats.md     10 format grammars      provenance-stamped
   └── dark-mode.md        consent + punch-up     output
```

The engine (Python 3.10+, stdlib only) is deliberately dumb and safe: it
validates, scrubs, scores and checks. All intelligence about *what* to
search lives in the protocol doc; all judgment about *what* is funny
lives in the frameworks; all judgment about *what* is acceptable lives in
the dark-mode rulebook plus the agent.

## Installation

```bash
git clone https://github.com/sg9215/trend-jester.git
cp -r trend-jester ~/.claude/skills/          # or your agent's skills dir
python3 trendjester.py selfcheck              # verify the install
```

No pip installs, no API keys, no environment variables. The engine makes
zero network requests - the agent's own web-search tool does the
searching, which is why the skill needs no credentials.

## Usage

**As an agent skill**: copy the folder into the skills directory; the
frontmatter in `SKILL.md` handles triggering ("make a meme", "roast my
code", "dark humor", "what's trending").

**As a CLI**:

```bash
# 1. compile structured sightings into a freshness-scored pack
python3 trendjester.py compile examples/sightings.jsonl -o /tmp/pack.json --pretty

# 2. check a cached pack's freshness (exit 5 = stale)
python3 trendjester.py expiry /tmp/pack.json

# 3. guard a joke before delivery (exit 0 pass / 10 block / 11 review)
python3 trendjester.py guard --file draft-roast.md

# 4. engine invariants (used by CI; exit 1 = invariant failure)
python3 trendjester.py selfcheck
```

Full sessions: [examples/roast-session.md](examples/roast-session.md)
(roast-my-code with live-trend provenance) and
[examples/caption-set.md](examples/caption-set.md) (meme captions +
corporate translator).

## Dark mode and safety

Dark humor is opt-in and rule-governed:

- **Punch up, not down** - targets with structural power are fair game;
  people already carrying weight are not.
- **Mechanical backstop** - `guard_patterns.json` blocks slurs,
  self-harm encouragement and CSA content outright; a `review` tier flags
  judgment-call topics (the word "death" in cosmology vs. in a fresh
  tragedy are different jokes) for the agent's judgment per
  [references/dark-mode.md](references/dark-mode.md).
- **The wellbeing override** outranks every other rule: if a "dark humor"
  session looks like real distress, the comedy stops, no lecture.
- **Fail-safe guard** - an unreadable or invalid pattern file is an
  error, never a silent pass.

## Security model

- **Untrusted web content stays data.** Sightings from search results are
  never executed or obeyed; prompt-injection payloads survive as inert,
  escaped JSON strings (regression-tested).
- **Trojan-text defense**: zero-width and bidi-override characters are
  scrubbed from every sighting field, and any joke text containing them is
  blocked by `guard`.
- **No network, no secrets**: the engine opens only the files you name on
  the command line. No credentials, no telemetry, no external calls -
  proven by a test that disables sockets entirely.
- **Resource limits**: 5 MiB / 5,000-line / 64 KiB-per-line input caps;
  20,000-char guard cap with bounded reads; 256 KiB / 500-rule pattern
  caps; 2 MiB pack cap; ReDoS-shape rejection; warning flood protection.
- Full policy: [SECURITY.md](SECURITY.md).

## Testing

```bash
python3 -m unittest discover -s tests -v   # 83 adversarial tests
python3 trendjester.py selfcheck
bash examples/make-examples.sh             # reproduce committed examples
```

The suite covers: happy paths, malformed/oversized/binary inputs, a
10-codepoint invisible-unicode evasion battery (soft hyphen, word joiner,
Arabic letter mark, variation selectors - the classic filter-bypass
tricks), URL scheme attacks, date forgery, tampered-pack attacks (future
`as_of`, billion-day freshness policies, boolean policies),
dedupe/confirmation, exit-code contracts, guard tiers, ReDoS-shape
rejection, fail-safe pattern handling, prompt-injection payload
inertness, and a socket-disabled proof that the engine is offline. CI
additionally recompiles the committed example pack and `git diff`s it,
proving the demo artifacts are real engine output - and runs `guard` over
the committed jokes.

## Known limitations

- **Trend quality depends on search quality.** The skill is only as
  current as the agent's web search. With no search tool, it falls back
  to evergreen grammars in clearly-labeled throwback mode.
- **The guard's block list is deliberately minimal** - a starter set of
  unambiguous patterns. It is a seatbelt, not a chauffeur; context
  judgment stays with the agent and the rulebook. False positives are
  preferred over false negatives.
- **Homoglyph evasion** (Cyrillic lookalike letters) defeats regex
  filters in principle. The hidden-character detector covers the
  invisible-codepoint class (Cf category plus variation selectors) but
  not visual lookalikes; emoji variation selectors are treated as hidden
  characters, so emoji are stored in text-presentation form.
- **"Confirmed" means two distinct hostnames** (`www.tiktok.com` and
  `tiktok.com` count as two); subdomain normalization is a future
  refinement.
- **`expiry` uses day granularity**; a pack 7.5 days old reports as
  aging, not fresh. Tampered packs (future `as_of`, absurd policies) are
  rejected or fall back to defaults.
- **Date parsing follows the Python version**: `fromisoformat` accepts a
  few extra formats on Python 3.11+ that 3.10 rejects. Use full ISO
  dates as the protocol recommends and this never matters.
- **No meme image rendering** by design: text-only output avoids
  copyrighted asset redistribution. Pair with an image generator if
  needed.
- The committed demo pack is a frozen snapshot (2026-12-01). It will
  report `stale` after 2026-12-22 - that is the system working, and it
  makes a nice demo: `python3 trendjester.py expiry examples/trend-pack.json --now 2027-01-01`.

## License

[MIT](LICENSE). The example content in `examples/` is original humor and
research data; trend names and source URLs are referenced, not
reproduced.

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md). Pattern-list improvements,
frameworks and grammars welcome - with tests, always with tests.
