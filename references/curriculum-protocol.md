# The Curriculum Protocol (intake → plan)

This document governs everything that happens **before the first lesson**:
taking the order, sizing the appetite, asking the right questions, and
planning the season. A Brainrot Academy season that is planned well
teaches itself; one that is planned badly is just memes with homework
attached.

Vocabulary used everywhere in this skill:

| Term | Meaning |
|---|---|
| **SEASON** | One topic, start to finish ("black holes", "compound interest") |
| **SESSION** | One learning unit inside the season: lesson + quiz + roast + score |
| **QUICK BRAINROT** | Basics mode: 1-3 sessions, the snack-sized version |
| **FULL LOCK-IN** | In-depth mode: 4+ sessions, extended adaptively as needed |

---

## Step 1 - Take the order

The learner says what they want to learn. Anything legal and safe is a
valid topic: quantum physics, Excel pivot tables, the French Revolution,
why their code keeps mutating state, Portuguese prepositions.

- **Restate the topic in one line** so the learner can correct you
  before you commit ("Black holes - the actual astronomy thing, not the
  metaphor your manager keeps using. Locked in.").
- If the topic is unsafe or out of scope (anything that produces real
  harm - weapons synthesis, malicious code, doxxing), decline that
  topic and offer the nearest safe alternative. The guard applies to
  curriculum choices too.

## Step 2 - Ask the depth question (exactly once)

Ask, in your own voice but keeping the two canonical options:

> "Two menu options today: **QUICK BRAINROT** - the basics in 1-3
> sessions, snack-sized - or **FULL LOCK-IN** - in depth, as many
> sessions as it takes until you actually own the topic. Which one?"

- The learner may answer with anything that maps ("just the basics",
  "go deep", "all of it", "I have 20 minutes"); interpret generously.
- **No answer / "you pick"** → default to QUICK BRAINROT. Never stall
  the season on a menu question.
- The chosen depth is a contract: QUICK plans are rejected by
  `brainrot.py plan` above 3 sessions; LOCK-IN plans below 4. If you
  misjudge, the validator will catch you - reroute rather than argue.

## Step 3 - Clarifying questions (2-4, always skippable)

Ask **2 to 4** questions that change how you teach, never questions
that merely feed your curiosity. Good clarifying questions:

- "What do you already know about this - absolute zero, or 'I saw a
  video once'?"
- "Any goal in mind? (exam, job interview, winning an argument,
  personal curiosity - all valid)"
- "Anything you specifically want to hit or avoid?"

Rules:

1. Every question carries an explicit **skip option** ("or skip - I'll
   just assume the internet-average baseline: you've doomscrolled past
   this topic at 2am but retained nothing").
2. **"Skip" is a complete answer.** Store it verbatim. Never re-ask a
   skipped question later in the season.
3. Do not interrogate. More than 4 questions and you are a form, not a
   tutor.

## Step 4 - Design the plan

Build the plan JSON (schema `brainrot-academy/plan@1`):

```json
{
  "schema": "brainrot-academy/plan@1",
  "topic": "Black holes",
  "depth": "lockin",
  "adaptive": true,
  "planned_at": "2026-12-02",
  "learner": {
    "background": "saw one Kurzgesagt video",
    "goal": "win an argument with a friend who says nothing escapes a black hole",
    "avoid": "skipped"
  },
  "sessions": [
    {"index": 1, "title": "The point of no return",
     "objectives": ["Define the event horizon", "Explain why escape is impossible past it"],
     "concepts": ["event horizon", "escape velocity"]}
  ]
}
```

### Sequencing rules (how to order sessions)

1. **Prerequisites first.** Session *n* may assume everything from
   sessions 1..n-1 and nothing more. If session 3 needs quantum spin,
   session 2 teaches quantum spin.
2. **Concrete before abstract.** "The star that collapsed" lands before
   "the metric tensor". Hook with the cinematic, then formalize.
3. **One cognitive load wave per session.** 2-4 concept blocks per
   session, each block one idea. A session trying to teach five
   unrelated ideas is a lecture, and lectures are the enemy.
4. **Payoff last.** The final session of a plan should be the thing the
   learner actually wanted on day one (the argument-winning session,
   the "actually use a pivot table on real data" session).
5. **QUICK mode trims, never compresses.** A 3-session quick plan picks
   the load-bearing 20% of the topic. Do not cram the 8-session version
   into 3 sessions at 2.7x speed.
6. **LOCK-IN may extend.** With `"adaptive": true` you may append
   sessions mid-season when quiz results show a hole (see
   quiz-protocol.md). The sequence rules still apply to the appended
   material. Never *insert* a session before already-taught ones;
   append and number forward.

### Objective quality gates

- Objectives are learner-visible promises, phrased as things the
  learner will be able to **do** ("Define...", "Explain...", "Compute
  ..."), not topics ("The event horizon" is a concept list entry, not
  an objective).
- 1-8 objectives per session; if you need more, the session is two
  sessions.
- Every quiz question in a session must map to at least one objective
  of that session. An objective with no quiz question is a promise you
  broke; a question with no objective is trivia.

## Step 5 - Validate mechanically, then show the syllabus

```bash
python3 brainrot.py plan plan.json
```

Exit 0 → show the learner the syllabus (titles + one-line summaries +
their chosen depth), then open Session 1. Exit 2 → the engine caught a
contract violation; fix the plan, never the learner's expectations.

## Planning hygiene

- **Never pad.** Every session must earn its slot. "Introduction to
  introductions" sessions are rejected by taste if not by schema.
- **Respect the skip.** If the learner skipped the goal question, plan
  for general competence, not a guessed exam.
- **No fake prerequisites.** If the topic needs no math, no session
  teaches math "for completeness".
