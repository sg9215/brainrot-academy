# Changelog

All notable changes to this project are documented here. The format
follows [Keep a Changelog](https://keepachangelog.com/) and the project
adheres to [Semantic Versioning](https://semver.org/).

## [2.0.0] - 2026-12-02

### Changed

- **Renamed and re-focused: `trend-jester` → `brainrot-academy`.**
  v1 answered "what is trending?" — which is a feature, not a product.
  v2 turns the same evergreen trend engine into a study tool: the
  learner names a topic, the agent plans a season, teaches it through
  current memes, quizzes them, and roasts the wrong answers before
  repairing them. Old URLs redirect; v1 remains visible in the git
  history.

### Added

- Curriculum protocol: intake, depth probe (QUICK BRAINROT 1-3
  sessions / FULL LOCK-IN 4+ adaptive), skippable clarifying
  questions, sequencing rules, objective quality gates.
- `brainrot.py plan`: mechanical validation of curriculum plans
  (depth contract, sequential numbering, objective bounds).
- `brainrot.py quiz`: deterministic MCQ grading with schema-validated
  authoring (5-10 questions, lazy-option ban, duplicate detection,
  mandatory repair text), verdicts for correct/wrong/skipped/invalid,
  and roast-tier assignment.
- Roast tiers with engine-issued guidance: Certified Menace / Locked
  In / Certified Mid / Cooked / Terminal Brainrot.
- `brainrot.py record` / `report`: opt-in, local-only transcript with
  size caps and minimal field projection.
- Session protocol: meme-vehicle mapping table, vibe checks
  (retrieval-practice micro-doses), TL;DR recaps, roast-calibration
  rules for struggling learners.
- Dark-mode extensions for the education context: disability-mocking
  and mental-health-mock block/review patterns, safe words, the
  wellbeing override, the 30-day tragedy rule, volunteered-material
  boundaries.
- Worked example season (plan, lesson excerpt, quiz, answers, graded
  result) with a deterministic regeneration script.

### Kept from v1 (the evergreen core)

- Zeitgeist refresh protocol: live-web trend research, JSONL
  sightings, `compile` with scrubbing/dedupe/freshness scoring,
  `expiry` freshness gate, throwback-mode fallback.
- Two-tier guard with hidden-character detection and
  catastrophic-backtracking protection for pattern files.
- Zero dependencies, offline engine, documented exit codes, engine
  selfcheck invariants.

## [1.0.0] - 2026-12-01

Initial release as Trend Jester: evergreen meme and dark-humor engine
for AI agents (trend pack compiler, expiry gate, guard backstop,
humor frameworks, evergreen format grammars).
