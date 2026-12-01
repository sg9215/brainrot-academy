# Security Policy

## Supported versions

The `main` branch receives fixes. Releases are tagged from `main`.

## Reporting a vulnerability

Open a private security advisory on this repository (Security →
"Report a vulnerability") or email the maintainer. Please include a
reproduction and, if possible, a failing test. Reports are triaged
within 72 hours; credited disclosures are welcome.

## Threat model (what this skill defends against)

| Threat | Mitigation |
|---|---|
| Prompt injection via trend sightings / web content | Sightings are data, never instructions; every field scrubbed (zero-width, bidi, variation selectors) and bounds-checked before use; engine never fetches sighting URLs |
| Malicious or lazy model-authored quizzes | Strict schema validation (sizes, keys, duplicates, lazy options, answer-key existence); invalid quizzes rejected with exit 2, never half-graded |
| Invented scores / fake grades | Grading is deterministic engine code; the skill text forbids the agent from inventing or adjusting scores |
| Harmful roast output | Two-tier guard (block/review) over all learner-facing roast/lesson text + the roast contract in `references/dark-mode.md` (consent, safe words, wellbeing override). Guard detection is emoji-aware (real emoji sequences pass; zero-widths adjacent to ASCII are blocked) and pattern-matches against a homoglyph-folded copy so lookalike-letter tricks cannot smuggle slurs |
| ReDoS via pattern files | Pattern files are size-capped, count-capped, length-capped (400 chars/pattern), and rejected on nested-quantifier and overlapping-alternation-with-repetition shapes. The detector is a heuristic, not a proof — treat `--patterns` as trusted operator config, exactly like any other local configuration file |
| Forged result files | `record` validates result numbers (integer `correct <= total`, finite `score_pct` in 0-100) before anything reaches the transcript; `report` re-validates every transcript line and skips insane values instead of crashing |
| Resource exhaustion via oversized inputs | Byte/line caps on sightings, packs, quizzes, answers, transcripts, and guard text; warning caps on skip floods; deeply-nested JSON rejected cleanly (no decoder recursion blowups) |
| Data destruction | Output == input invocations refused; atomic writes via temp file + rename for generated files |
| Privacy | Transcript opt-in, local-only, append-only, minimal fields (no names, no roasts, no URLs); no telemetry; no network egress from the engine |

## Non-goals

- The guard is a regex backstop, not a classifier: it catches
  categories, not novel phrasings. The protocol rules and the
  operator's judgment are part of the security model.
- The engine does not fact-check lesson content; subject-matter
  accuracy is the teaching agent's responsibility.
- The transcript append is read-then-write; under concurrent writers
  the line cap could be momentarily exceeded. It is a single-user,
  local file by design — not a concurrency primitive.
