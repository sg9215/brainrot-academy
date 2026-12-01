# Contributing

Thanks for wanting to make learning funnier. Keep the bar high: this
repo's value is that everything in it actually works.

## Ground rules

- **Zero runtime dependencies.** The engine is a single
  standard-library-only Python file. If you need a package, the
  answer is no.
- **The engine never touches the network.** Web research is the
  agent's job; the engine validates, grades, and guards.
- **Determinism is a feature.** Grading, tiers, and freshness must
  stay in code, not model judgment.
- **Tests or it didn't happen.** Every behavior change ships with a
  test that fails before the change and passes after.

## What contributions look like

### Guard patterns (`guard_patterns.json`)

New `block` or `review` patterns need:

1. A test proving the pattern fires on a representative string —
   include an obfuscated variant (leetspeak, letter-spacing, or a
   Cyrillic/Greek homoglyph) if the pattern targets a category that
   gets obfuscated.
2. A test proving clean text in the same register still passes (no
   false positives on innocent phrasing — remember emoji sequences
   and subject-matter terms like "fat tails" in statistics lessons).
3. Regex hygiene: case-insensitive, leetspeak-tolerant where relevant,
   no nested-quantifier or overlapping-alternation-with-repetition
   shapes, ≤ 400 chars — the loader rejects all of these.

### Engine changes (`brainrot.py`)

- Add or change behavior → add tests under `tests/`.
- New constants stay documented; new exit codes are forbidden unless
  absolutely necessary (scripting depends on the current contract).
- Run `python3 brainrot.py selfcheck` and the full suite before
  opening a PR.

### Protocol changes (`references/*.md`)

The protocols are the pedagogy. Changes to the roast contract
(`dark-mode.md`) in the permissive direction need a very good
argument. Changes in the restrictive direction need a guard-pattern
companion when the rule is mechanically expressible.

### Docs and examples

- `examples/make-examples.sh` must regenerate the committed examples
  byte-for-byte (CI enforces this). If you change example source
  data, regenerate and commit.
- No invented statistics, stars, or benchmarks. Claims cite sources.

## Development setup

```bash
git clone https://github.com/sg9215/brainrot-academy.git
cd brainrot-academy
python3 brainrot.py selfcheck
python3 -m pytest tests/ -q
```

## Pull requests

Small, single-purpose, well-described. A PR that touches the guard
should say so loudly in the title. A PR that weakens a test to make
it pass will be closed — fix the behavior instead.
