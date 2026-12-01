# Changelog

All notable changes to Trend Jester are documented here. The format
follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and the
project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [1.0.0] - 2026-12-01

### Added

- **Zeitgeist Refresh Protocol** (`references/trend-protocol.md`): the
  evergreen core - dated search query templates, a 14-day recency window,
  a no-hallucinated-trends rule, and a JSONL sighting schema with
  per-field validation rules. The skill ships a protocol, not a frozen
  meme library.
- Trend pack format `trend-jester/pack@1`: validated, deduplicated
  trends with per-trend freshness scores (100 at capture, decaying to 0
  at 60 days), `emerging`/`confirmed` status (two independent hosts
  required for confirmation), source URLs, capture dates and an `as_of`
  pack date.
- `compile` command: sightings JSONL to trend pack with full field
  validation (kinds, platforms, http(s) URLs with clean hosts, bounded
  lengths, ISO dates with future-tolerance of 2 days and a 90-day age
  ceiling), zero-width/bidi character scrubbing, case-insensitive dedupe
  keeping the freshest sighting, recency sorting, `--max` cap (1-200),
  atomic writes, `--force` overwrite control, `--now` pinning for
  reproducible compiles, and stdout output via `-o -`.
- `guard` command: two-tier joke safety check. Block tier (slurs in
  leet-tolerant regex form, self-harm encouragement, CSA references,
  hidden/bidi characters), review tier (judgment-call topics requiring
  the rulebook in `references/dark-mode.md`). Distinct exit codes
  (0 pass / 10 block / 11 review / 2 config failure). Fail-safe: a
  missing, malformed or invalid-regex pattern file is an error, never a
  pass.
- `expiry` command: pack freshness as `fresh` (<= 7 days) / `aging`
  (<= 21 days) / `stale` (exit 5), with policy fields read from the pack
  and sane fallbacks.
- `selfcheck` command: engine invariants (pattern file compiles, recency
  scoring monotonic, bidi scrub works, synthetic-pattern pipeline blocks
  and passes correctly).
- `guard_patterns.json`: versioned starter pattern set with documented
  block/review tiers; tests use synthetic tokens, never live content.
- Humor frameworks (`references/humor-frameworks.md`): eight comedic
  structures (format mapping, escalation ladder, bathos, deadpan,
  specificity, callbacks, roast structure, dark-humor lanes) plus
  punchline ratio rules.
- Evergreen meme format grammars (`references/meme-formats.md`): ten
  multi-year format grammars (nobody:/me:, Drake, distracted boyfriend,
  expanding brain, tell-me-you-X, POV, this-is-fine, two-button,
  progress-bar, expectation-vs-reality), caption anatomy and
  sound-format timing mapping.
- Dark-mode rulebook (`references/dark-mode.md`): opt-in consent gate,
  punch-up-not-down rule with the cost-to-target test, no-fly zones, the
  30-day fresh-tragedy rule, the review-tier judgment procedure, the
  wellbeing override (outranks every other rule) and the
  adjacent-safe-joke escalation valve.
- Examples: real trend pack captured from live web research on 2026-12-01
  (`examples/sightings.jsonl` -> `examples/trend-pack.json`, regenerated
  deterministically by `examples/make-examples.sh`), a full roast-my-code
  session transcript and a meme-caption + corporate-translator set, both
  guard-verified in CI.
- Adversarial test suite (83 tests): happy paths, malformed/oversized/
  binary inputs, hostile unicode, URL scheme attacks, date forgery,
  dedupe and confirmation, exit-code contracts, guard tiers and fail-safe
  behavior, prompt-injection payload inertness, determinism with pinned
  `--now`, and a socket-disabled proof that the engine is fully offline.
- CI workflow: Python 3.10-3.13 matrix, compile check, full test suite,
  selfcheck, example regeneration diff (proves committed examples are
  real engine output) and guard verification of the committed jokes.

### Security

- Engine makes zero network requests (proven by test), performs no
  dynamic execution (`eval`/`exec`/`shell=True` banned by test), uses
  only stdlib, and requires no credentials or environment variables.
- All web-derived content is treated as data: validated, scrubbed and
  re-emitted as inert JSON strings; injection payloads remain escaped
  text (regression-tested).
- Resource limits throughout: 5 MiB / 5,000-line / 64 KiB-line input
  caps, 20,000-char guard cap, 200-trend pack cap, 20-line warning flood
  cap.

### Hardened after an independent pre-release audit

- **Fixed (critical): invisible-codepoint guard bypass.** The
  hidden-character detector previously enumerated a fixed list of ranges;
  9 codepoints (U+2060-U+2064, U+00AD, U+061C, U+180E, U+FE00-U+FE0F)
  could smuggle blocked terms past every block-tier regex and survive
  compile scrubbing. The detector is now category-based (all of Unicode
  `Cf` plus variation selectors) and a 10-codepoint evasion battery is a
  regression test.
- **Fixed (high): tampered-cache freshness forgery.** `expiry` now
  rejects packs dated more than 2 days in the future, and freshness
  policies that are boolean, non-integer or absurdly large (a
  billion-day window) fall back to compiled-in defaults, so a modified
  cache can no longer declare itself fresh forever.
- **Fixed: ReDoS-shaped pattern rejection.** `guard --patterns` files
  are capped (256 KiB, 500 rules per tier), must declare version 1, and
  nested-quantifier patterns like `(a+)+` are rejected at load time
  instead of hanging the guard.
- **Fixed: bounded reads.** Guard text and pack files are read with
  explicit caps rather than slurped before validation.
- **Fixed: BOM handling.** UTF-8 BOMs are treated as encoding markers
  (`utf-8-sig`) - a Windows-saved draft no longer false-blocks, and a
  BOM'd sightings file no longer loses its first record.
- **Fixed: output-file hygiene.** Compiled packs are written mode 0644
  (not `mkstemp`'s 0600), and `compile` refuses to use its input file as
  output even with `--force`.
- Documented exit code 1 (selfcheck invariant failure) everywhere exit
  codes are listed, plus known limitations: homoglyph evasion residual
  gap, hostname-literal confirmation semantics, Python-version date
  parsing drift, emoji variation selectors stored as text-presentation.
- Test suite grew from 65 to 83 tests, all covering the audit findings.

## [Unreleased]

Nothing yet.
