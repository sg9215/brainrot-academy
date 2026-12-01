#!/usr/bin/env bash
# Regenerate the committed engine outputs (trend pack, graded quiz
# result) deterministically, and assert that every committed input
# (plan, quiz) still validates. CI runs this and fails if `git diff`
# shows a change: the committed examples must be exactly what the
# engine produces from the committed inputs.
#
# Clocks are pinned (--now) so the outputs are identical no matter
# when the script runs. Exit non-zero on the first failure.
set -euo pipefail
cd "$(dirname "$0")/.."

PINNED_NOW="2026-12-02T12:00:00+00:00"

echo "== validating the example curriculum plan =="
python3 brainrot.py plan examples/curriculum-plan.json

echo "== compiling the example trend pack (pinned clock) =="
python3 brainrot.py compile examples/sightings.jsonl \
    -o examples/trend-pack.json --pretty --now "$PINNED_NOW" --force

echo "== checking pack freshness against the pinned clock =="
python3 brainrot.py expiry examples/trend-pack.json --now "$PINNED_NOW"

echo "== grading the example quiz (pinned clock) =="
python3 brainrot.py quiz examples/quiz.json examples/answers.json \
    -o examples/quiz-result.json --now "$PINNED_NOW" --force

echo "== asserting the graded tier matches the transcript story =="
python3 - << 'EOF'
import json, sys
result = json.load(open("examples/quiz-result.json"))
expected = {"correct": 4, "total": 6, "tier": "mid", "label": "Certified Mid"}
assert result["correct"] == expected["correct"], result["correct"]
assert result["total"] == expected["total"], result["total"]
assert result["tier"] == expected["tier"], result["tier"]
assert result["tier_label"] == expected["label"], result["tier_label"]
assert result["skipped"] == 1, result["skipped"]
print("ok: 4/6, 1 skipped, tier mid - matches session-transcript.md")
EOF

echo "== engine invariants =="
python3 brainrot.py selfcheck

echo "examples regenerate cleanly."
