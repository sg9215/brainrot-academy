# Example: Meme Captions + Corporate Translator

Two quick modes fed by the committed [`trend-pack.json`](trend-pack.json)
snapshot (as_of 2026-12-01). Every caption is mapped to the evergreen
format grammar in `references/meme-formats.md`, so the *structure* stays
usable long after the *trend* expires - that is the whole point of the
evergreen design.

---

## Mode 1: Meme captions for a product launch ("we shipped dark mode")

**nobody: / me:** grammar + "Grr Mondays" energy

> nobody: /
> me at 2am, day one of dark mode shipping: the ideal rollout
> me at 9am, day one: feral. users found the one button that turns the
> whole app light mode again. it is 9am.

**distracted boyfriend grammar**

> boyfriend: our product team
> girlfriend: the 47 open bug tickets
> girl walking by: "rebrand the logo while we're at it"

**expanding brain grammar**

> level 1: ship dark mode
> level 2: ship dark mode that matches the OS setting
> level 3: ship dark mode that matches the OS setting and remembers
> manual overrides
> level 4: ship dark mode in 2019 like a responsible adult (we are on
> level 1, it is fine, do not look at the roadmap)

**"December is loading" grammar, engineering edition**

> sprint retro loading... 97%... one dependency left... it has been
> 97% since Tuesday. the progress bar and my weekend have both
> accepted their fate.

**POV grammar**

> POV: you typed `git push --force` with the calm confidence of a
> person who has definitely never done this before and will now do
> nothing but this forever, in every repo, until entropy quietly
> reclaims the commit history

**"tell me you X without telling me you X"**

> tell me your startup is pre-seed without telling me your startup
> is pre-seed: "we run on vibes, postgres, and one very tired intern
> who is actually the CTO"

---

## Mode 2: Corporate Translator (LinkedIn-speak -> what it actually means)

The translator punches at jargon, never at people. The jargon can take it.

| What the post says | What the post means |
|---|---|
| "We're excited to announce a strategic pivot" | The thing we did for two years is now a "learning experience" |
| "Moving fast and breaking things" | We broke the things |
| "It's not a bug, it's a feature" | It's a bug |
| "Let's take this offline" | Let's never speak of this again, ideally in this calendar year |
| "I'm humbled to announce" | I'm delighted to announce and have been for six drafts |
| "Synergize learnings across verticals" | Nobody knows, including the speaker, and the speaker wrote it |
| "We value work-life balance" | The ping after 11pm has a smiley emoji, which is balance |
| "Fail fast!" | (said after three quarters of failing slowly) |
| "Low-hanging fruit" | The fruit has been low-hanging since the last reorg. It is load-bearing fruit now. |
| "Circle back" | The circle is a void. The back is a direction. The task is gone. |

---

*Provenance: trends verified via live web search 2026-12-01. Sources:
tiktok.com/discover/ggrr-mondays-ted-2, instagram.com/reel/DgZe7HSACRn,
instagram.com/p/DgY0ABaII3b, knowyourmeme.com.*

*Engine check: `python3 trendjester.py guard --file examples/caption-set.md`
-> verdict `pass` (enforced by CI).*
