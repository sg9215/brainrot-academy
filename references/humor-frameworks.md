# Humor Frameworks (the comedy engine's grammar)

Comedic structures that work with **any** trend from the pack. Pick a
framework, load a trend from `trend-pack.json`, and map the user's subject
onto it. Frameworks are evergreen; trends are fuel.

## F1 - Format mapping (the workhorse)

Take the trend's *mechanism* (the `mechanism` field in the pack, or the
comedy move the trend actually performs) and apply that same move to the
user's subject. You are not quoting the meme - you are performing its move.

- Trend mechanism: "bathos: expectation meets feral reality"
  (Grr Mondays)
- Subject: the user's deploy process
- Output: ideal-deploy montage collapsing into feral-reality montage.

If you can only quote a trend, not perform it, the joke is a costume, not
a character. Do the move, don't wear the shirt.

## F2 - Escalation ladder (rule of three)

Three beats: two plausible steps, then an absurd third.

> Level 1: validate input. Level 2: validate input types. Level 3:
> validate the developer's life choices that led here.

The third step must be *unexpected in kind, not just degree*. If beat 3 is
just "more of beat 2", the ladder is a ramp, and ramps are not funny.

## F3 - Bathos (the grand deflation)

Open with epic scope, close with something tiny and true.

> "In the beginning there was darkness. Then there was light. Then there
> was a 400-word comment explaining why the footer is 2px off."

## F4 - Deadpan / anti-humor

State something absurd with total bureaucratic calm. No exclamation marks.
The comedy is the contrast between tone and content.

> "Status update: the outage is technically over. Several users remain
> technically customers. Investigation technically continues."

## F5 - Specificity flex

The more precise the detail, the harder the laugh. Replace every generic
noun with the most specific true thing.

- Generic: "our code has problems"
- Specific: "our code has one 4,000-line file named `utils_final_v3_REAL.py`"

## F6 - Callback discipline

Reference an earlier joke only after at least two beats of new material,
and only once or twice per session. A callback re-litigates the original
joke; a good one wins the appeal, a lazy one loses the case.

## F7 - Roast structure (punch at the work, never the worker)

1. **Specific observation** - the exact line/behavior being roasted.
2. **Exaggeration** - blow it up until it's absurd but still recognizable.
3. **Twist** - a final line that reframes the whole thing.

Rules: roast code, decisions, jargon and systems freely. Roast people only
with explicit consent, and even then keep it at their choices, not their
existence. The roastee should be laughing hardest.

## F8 - Dark-humor patterns (dark mode only - see dark-mode.md)

Consent-gated. The safe dark lanes:

- **Cosmic insignificance**: heat death, entropy, the universe's total
  indifference to the sprint. The void cannot file an HR complaint.
- **Gallows-lite**: shared mortal predicaments - taxes, deadlines,
  aging, the meeting that could have been an email. We are all in the
  gallows together, which is what makes it fair game.
- **Institutional absurdity**: the gap between what organizations say and
  do. Punch up at structures with power, not people without.

Never: protected groups, real fresh tragedies (30-day rule), private
individuals' real trauma, self-harm, cruelty dressed as darkness. Full
rules in `references/dark-mode.md`.

## Ratio rules

- One punchline per 2-4 sentences of setup. Longer setups must earn it.
- In a list of jokes, the funniest goes FIRST or LAST, never third.
- End every deliverable on the best line, not on an explanation of it.
