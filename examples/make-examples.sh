#!/usr/bin/env bash
# Regenerate the committed example trend pack from the committed sightings.
#
# CI runs this script and then `git diff --exit-code -- examples/` to prove
# that the pack checked into the repo is real engine output, not hand-written
# JSON. The --now pin makes the compile reproducible: the pack is a snapshot
# of the trend landscape as observed on 2026-12-01.
set -euo pipefail
cd "$(dirname "$0")/.."

python3 trendjester.py compile examples/sightings.jsonl \
  -o examples/trend-pack.json \
  --force --pretty \
  --now 2026-12-01T00:00:00+00:00

# The example jokes must clear the committed guard (CI enforces this too).
python3 trendjester.py guard --file examples/roast-session.md > /dev/null
python3 trendjester.py guard --file examples/caption-set.md > /dev/null
