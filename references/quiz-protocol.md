# The Quiz Protocol (author, grade, roast, repair)

Every session ends with an MCQ quiz, graded **deterministically by the
engine**, followed by roasts of the wrong answers and a scored roast
ceremony. This document is the contract for authoring quizzes and for
composing the roasts the engine's result file calls for.

The pedagogy is not decoration: quizzing after study is the
best-evidenced learning technique we have (the "testing effect" -
retrieval practice beats re-reading and even beats concept mapping,
and feedback after each question is what stops a wrong answer from
hardening into a false memory). The roasts exist so the feedback is
*memorable* - related humor aids retention; cruelty does not. So the
roast is always attached to the repair.

## Step 1 - Author the quiz (agent output, engine-validated)

Write the quiz JSON (schema `brainrot-academy/quiz@1`), 5-10 questions
covering **this session's objectives**:

```json
{
  "schema": "brainrot-academy/quiz@1",
  "quiz_id": "blackholes-lockin-s1-001",
  "topic": "Black holes",
  "session": {"index": 1, "of": 6, "title": "The point of no return"},
  "questions": [
    {
      "id": "q1",
      "prompt": "Past the event horizon, escaping a black hole requires...",
      "options": [
        {"key": "A", "text": "More thrust than any real rocket carries"},
        {"key": "B", "text": "Moving faster than light"},
        {"key": "C", "text": "A very good lawyer"},
        {"key": "D", "text": "Nothing - escape is possible, just slow"}
      ],
      "answer": "B",
      "why": "The event horizon is defined as the boundary where escape velocity equals light speed. Since nothing outruns light, nothing escapes - not even information. That's why it's called a horizon: a point of no return, not a wall."
    }
  ]
}
```

### Authoring rules (enforced by `brainrot.py quiz` - it will reject violations)

- **5-10 questions.** Fewer is not a quiz; more is a gauntlet.
- **2-6 options** with keys `A`-`F`, each option a distinct text. Two
  options saying the same thing in different words is not a choice -
  the engine rejects duplicates.
- **Exactly one** `answer` key per question, and it must be one of
  that question's option keys.
- **`why` is mandatory** (≤ 500 chars). It is the repair text shown
  with every missed question. Write it as the explanation you wish the
  internet had given you: the real reason, in plain words, no irony -
  the roast carries the humor; the repair carries the truth.
- **No "all/none of the above"** options. Every distractor must stand
  alone. (Mechanically rejected.)

### Style rules (protocol judgment, not mechanically checkable - the
### quiz schema has no objective references)

- **One objective, one question, minimum.** Every session objective
  gets at least one question; no question tests an objective the
  session never taught. You are the only auditor of this rule - keep
  yourself honest.
- Distractors must be **plausible**: real misconceptions, near-miss
  definitions, the thing people actually confuse. A distractor nobody
  would pick is filler.
- One joke option per question maximum, and it must still be
  obviously a joke even under exam stress ("A very good lawyer").
- Plain-language prompts; no trick phrasing whose difficulty comes
  from grammar instead of the concept.
- Difficulty arc: first question should be gettable (confidence
  builder), middle questions the real test, last question the
  stretch. Nobody should open the quiz with a faceplant.

**Before showing the quiz, run its text through the guard too** -
prompts, options and `why` fields are learner-facing just like roasts:

```bash
python3 brainrot.py guard --file quiz.json
```

(The guard reads any text file; a JSON file is just text to it. A
slur hidden in a quiz prompt is as unacceptable as one in a roast.)

## Step 2 - Collect answers

Show the learner each question with its options. Accept answers in any
convenience format the conversation allows ("1-B, 2-A, ...", one at a
time, or "skip"). Record skips as `null` - a skipped question is an
honest miss, not a void. Write the answers file:

```json
{"quiz_id": "blackholes-lockin-s1-001", "answers": {"q1": "B", "q2": null}}
```

The quiz file contains the answer key - it stays with the agent; the
learner only ever sees prompts and options.

## Step 3 - Grade with the engine (never by eye)

```bash
python3 brainrot.py quiz quiz.json answers.json -o result.json
```

Grading is code, not judgment: same quiz + same answers = same score,
same tier, same repair list, every time. The engine:

- counts correct / wrong / skipped / invalid,
- computes `score_pct`,
- assigns the **roast tier** (see table below),
- emits a `roast_brief`: tier guidance, the review list (every missed
  question with its correct answer), and the roast rules.

## Step 4 - Roast & repair (per wrong/skipped question)

For each miss, in question order, deliver **roast → correct answer →
why**:

1. **The roast** (1-3 lines) aims at the ANSWER, the CHOICE, and the
   shared human condition - never identity, appearance, income,
   family, or ability (see `dark-mode.md`). Skipped questions get the
   "you didn't even try" variant of the roast, calibrated lighter than
   a confidently-wrong one.
2. **The correction**: "It's **B** - " plus the `why` text, close to
   verbatim. This is the moment the actual learning happens; the roast
   is the delivery system, the `why` is the payload.
3. Wrong answers are the **best** teaching moments of the session -
   they show exactly where the meme vehicle didn't land. Treat each
   one as curriculum feedback for your next session with this learner.

## Step 5 - The score ceremony

Read `tier`, `tier_label`, `score_pct` from the result and deliver the
tier's roast, honoring the engine's `roast_brief.guidance`:

| score | tier | label | Roast direction |
|---|---|---|---|
| 100% | `untouchable` | Certified Menace | Punch at the *success* - suspicious competence, "touch grass", "you read the terms and conditions too, don't you" |
| >= 75% | `locked_in` | Locked In | Light roast of the specific misses, real respect for the hits |
| >= 50% | `mid` | Certified Mid | Heavy roast of the wrong answers only; every miss repaired |
| >= 25% | `cooked` | Cooked | Heavier roast, still answers-only; end with the comeback path |
| < 25% | `brainrot` | Terminal Brainrot | Maximum roast of the answers, then repair EVERY question, one sincere line of encouragement - dignity survives the bit |

Rules for the ceremony:

- **Always run the composed roast through `brainrot.py guard`** before
  the learner sees it. Exit 10 = rewrite, no exceptions; exit 11 =
  apply `dark-mode.md` judgment or rewrite.
- `brainrot` tier ceremonies MUST include the review list (from
  `roast_brief.review`) as a concrete "here's how you uncook yourself"
  section, and MUST include exactly one sincere encouragement line.
  The bit is the sugar; the syllabus is the medicine.
- 100% (`untouchable`) still gets roasted - about being insufferably
  correct. Nobody escapes the ceremony; that's the brand.
- Never invent a score. The engine's number is the number. If grading
  failed, say so and re-run - a fake score is a fake diploma.

## Step 6 - Offer the next move

After the ceremony: next session, quiz replay, or wrap. In an adaptive
plan, two consecutive sub-50% quizzes on the same concept block mean
you **append** a repair session for that concept (see
`curriculum-protocol.md` Step 4) - never silently rerun the same
session and hope.
