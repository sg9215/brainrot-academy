# Contributing to Trend Jester

Thanks for helping the jester stay current - ironically, by design, it
needs almost no maintenance to stay current. Contributions still welcome.

## Ground rules

1. **Quality over quantity.** A smaller project that works, is tested and
   is documented beats ten impressive-looking folders.
2. **Evergreen by construction.** Never hardcode current memes into the
   skill's core files. Trend data lives in run-time packs, never in
   `references/`, `SKILL.md` or the engine. If your change only works
   because "X is trending right now", it belongs in an example, clearly
   date-stamped, or in nothing at all.
3. **No new runtime dependencies.** The engine is stdlib-only, offline,
   and Python 3.10+. It should stay that way.

## What to contribute

- **Guard patterns** - additions to `guard_patterns.json` (block tier for
  unambiguous content, review tier for judgment calls). Include a test
  with a synthetic token, not live spicy content. False positives are
  acceptable; false negatives are not.
- **Format grammars** (`references/meme-formats.md`) - only structures
  with multi-year staying power. If it died within a season, it is a
  trend, not a grammar.
- **Humor frameworks** (`references/humor-frameworks.md`) - comedy
  structures that work with any fuel.
- **Engine hardening** - new adversarial test cases, edge-case fixes,
  clearer errors.

## Before you open a PR

```bash
python3 -m py_compile trendjester.py
python3 -m unittest discover -s tests -v
python3 trendjester.py selfcheck
bash examples/make-examples.sh && git diff --exit-code -- examples/
```

All four must pass. The last one proves the committed example pack is
real engine output - if your change alters compile output, regenerate the
example pack in the same PR and pin a new `--now` only if the schema
changed (schema changes need a version bump in `CHANGELOG.md`).

## Commit style

Meaningful messages, logically grouped changes, present tense ("add
two-button grammar", not "update stuff").

## License

By contributing you agree your contribution is licensed under the
project [MIT license](LICENSE).
