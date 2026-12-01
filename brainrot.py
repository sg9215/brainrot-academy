#!/usr/bin/env python3
"""brainrot - the Brainrot Academy engine.

Learn anything through the memes you were doomscrolling anyway.

Brainrot Academy is a study skill for AI agents: the user names a
topic, the agent plans a curriculum, teaches each session through
CURRENT internet trends (fetched live by the agent, compiled and
freshness-scored by this engine), then quizzes the user - and roasts
every wrong answer before correcting it. Dark humour is a feature,
safety is a release requirement.

Commands:

  plan      Validate a curriculum plan (depth rules, sequencing,
            objective quality gates) before teaching starts.
  compile   Turn raw trend "sightings" (JSONL gathered with the
            agent's own web-search tools) into a validated,
            deduplicated, freshness-scored trend pack.
  expiry    Report whether a cached trend pack is still fresh enough
            to teach from (fresh / aging / stale).
  quiz      Grade an agent-authored MCQ quiz against the user's
            answers: deterministic scoring, per-question repair
            notes, and a roast tier the agent must honor.
  guard     Check roast / lesson text against the dark-mode safety
            backstop: hard bans, review-tier phrases, hidden
            character tricks.
  record    Append a graded quiz result to the local transcript
            (opt-in, local-only, never transmitted).
  report    Summarize the transcript: sessions done, scores, tiers.
  selfcheck Run engine invariants (used by CI).

Design rules:

  - Zero dependencies. Python 3.10+.
  - The engine NEVER touches the network. The agent searches with its
    own tools and hands results over as data; this engine only
    validates, scores, grades and checks.
  - Grading is deterministic and lives in code, not in model
    judgment: the same quiz and answers always produce the same
    score, tier and repair list.
  - Fail safe: unusable input, unreadable pattern files or ambiguous
    verdicts are errors, never silent passes.

Exit codes (documented, scriptable):

  0   success (validation ok / grading ok / guard pass / pack fresh)
  1   selfcheck invariant failure
  2   usage, I/O, validation or configuration error (never a "pass")
  5   expiry: the trend pack is stale
  10  guard: verdict BLOCK
  11  guard: verdict REVIEW (needs human/agent judgment)

A guard run that cannot complete (missing pattern file, bad regex,
oversized text) exits 2. It must never be reported as "guard passed".
"""

from __future__ import annotations

import argparse
import datetime as _dt
import json
import math
import os
import re
import sys
import tempfile
import unicodedata
from urllib.parse import urlsplit

# --------------------------------------------------------------------------
# Constants and policy
# --------------------------------------------------------------------------

PROG = "brainrot"

PACK_SCHEMA = "brainrot-academy/pack@1"
PLAN_SCHEMA = "brainrot-academy/plan@1"
QUIZ_SCHEMA = "brainrot-academy/quiz@1"
RESULT_SCHEMA = "brainrot-academy/quiz-result@1"
LOG_SCHEMA = "brainrot-academy/log@1"
PATTERNS_SCHEMA = "brainrot-academy/guard-patterns@1"

KINDS = ("sound", "format", "phrase", "character", "hashtag", "event")
PLATFORMS = ("tiktok", "instagram", "youtube", "x", "reddit", "generic")

# Curriculum depth modes. QUICK ("the basics") is a snack: 1-3
# sessions. LOCKIN (in depth) commits: at least 4 sessions, may be
# extended adaptively while the season runs.
DEPTHS = ("quick", "lockin")
QUICK_SESSIONS_MAX = 3
LOCKIN_SESSIONS_MIN = 4
PLAN_SESSIONS_MAX = 50

MAX_TOPIC_LEN = 120
MAX_TITLE_LEN = 120
MAX_OBJECTIVE_LEN = 300
MAX_CONCEPT_LEN = 120
MAX_OBJECTIVES = 8
MAX_CONCEPTS = 12
MAX_ANSWER_NOTE_LEN = 500       # learner answers to clarifying questions
PLAN_MAX_BYTES = 256 * 1024

# Quiz shape: 5-10 questions, 2-6 options each, single answer key.
QUIZ_MIN_QUESTIONS = 5
QUIZ_MAX_QUESTIONS = 10
OPTION_KEYS = ("A", "B", "C", "D", "E", "F")
MAX_PROMPT_LEN = 500
MAX_OPTION_LEN = 200
MAX_WHY_LEN = 500
QUIZ_MAX_BYTES = 256 * 1024
ANSWERS_MAX_BYTES = 64 * 1024

# Roast tiers by exact score fraction (before rounding).
TIERS = {
    "untouchable": "Certified Menace",
    "locked_in": "Locked In",
    "mid": "Certified Mid",
    "cooked": "Cooked",
    "brainrot": "Terminal Brainrot",
}

TIER_GUIDANCE = {
    "untouchable": (
        "Perfect score. Punch at the SUCCESS, never the person: they "
        "beat the quiz, so the roast is about how suspiciously together "
        "their life is (touch grass, go outside, read a book without "
        "being quizzed). 1-2 lines, end with respect."
    ),
    "locked_in": (
        "Solid score. Light roast on the specific misses, respect for "
        "the hits. 2-3 lines max, then the corrections."
    ),
    "mid": (
        "Heavy roast on the WRONG ANSWERS ONLY - target the answer and "
        "the choice, never identity, appearance, income or ability. "
        "Every miss gets: roast, correct answer, the 'why'."
    ),
    "cooked": (
        "Heavier roast, still aimed at the answers only. Every miss "
        "gets: roast, correct answer, the 'why'. Close with the "
        "comeback path (what to review)."
    ),
    "brainrot": (
        "Maximum roast of the ANSWERS ONLY, then repair: correct "
        "answer plus explanation for EVERY question, a concrete review "
        "list, and exactly one sincere line of encouragement. The "
        "learner's dignity survives the bit. No exceptions."
    ),
}

MAX_NAME_LEN = 120
MAX_SUMMARY_LEN = 500
MAX_MECHANISM_LEN = 300
MAX_URL_LEN = 500

MAX_INPUT_BYTES = 5 * 1024 * 1024   # 5 MiB sightings file cap
MAX_INPUT_LINES = 5000              # per-file line cap
MAX_LINE_BYTES = 64 * 1024          # single-line cap
WARN_CAP = 20                       # max per-line warnings printed

FUTURE_TOLERANCE_DAYS = 2           # clock-skew allowance for captured_at
MAX_AGE_DAYS = 90                   # older than this is not a "current" trend
SCORE_FLOOR_DAYS = 60               # recency score decays to 0 at this age

FRESH_WITHIN_DAYS = 7               # pack younger than this: fresh
STALE_AFTER_DAYS = 21               # pack older than this: stale

GUARD_MAX_TEXT = 20000              # roast/lesson text length cap (chars)
MAX_PATTERN_FILE_BYTES = 256 * 1024  # guard pattern file cap
MAX_RULES_PER_TIER = 500             # guard pattern count cap
MAX_PACK_FILE_BYTES = 2 * 1024 * 1024  # trend pack file cap (2 MiB)

LOG_MAX_BYTES = 5 * 1024 * 1024     # transcript file cap
LOG_MAX_LINES = 1000                # transcript record cap

DEFAULT_PATTERNS_FILE = "guard_patterns.json"


# --------------------------------------------------------------------------
# Small utilities
# --------------------------------------------------------------------------

def _is_control(ch: str) -> bool:
    """True for characters that must never survive into pack output,
    lesson text or a roast: C0/C1 controls (except tab/newline/CR), the
    Unicode Cf (format) category - zero-widths, bidi overrides, soft
    hyphen, word joiner, Arabic letter mark - and the invisible
    variation selectors. Bidi overrides are the 'trojan source' trick;
    the rest are classic filter-evasion tricks (k<U+2060>ys).
    Category-based so future Cf additions are covered automatically.
    Education deserves better pranks."""
    cp = ord(ch)
    if cp in (0x09, 0x0A, 0x0D):
        return False
    if cp < 0x20 or 0x7F <= cp <= 0x9F:
        return True
    if 0xFE00 <= cp <= 0xFE0F:      # variation selectors (invisible)
        return True
    return unicodedata.category(ch) == "Cf"


def scrub(text: str) -> str:
    """Strip control/bidi/format characters, then collapse whitespace."""
    cleaned = "".join(ch for ch in text if not _is_control(ch))
    return " ".join(cleaned.split())


def find_control_chars(text: str) -> list[int]:
    """Codepoints of hidden/control characters present in text."""
    seen: list[int] = []
    for ch in text:
        cp = ord(ch)
        if _is_control(ch) and cp not in seen:
            seen.append(cp)
    return seen


def parse_when(value: str) -> _dt.datetime:
    """Parse an ISO 8601 date or datetime. Naive values are treated as
    UTC. Raises ValueError on anything else (including non-strings -
    defensive against callers handing over arbitrary decoded JSON)."""
    if not isinstance(value, str):
        raise ValueError("date must be an ISO 8601 string")
    raw = value.strip()
    if not raw:
        raise ValueError("empty date")
    if raw.endswith(("Z", "z")):
        raw = raw[:-1] + "+00:00"
    parsed = _dt.datetime.fromisoformat(raw)
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=_dt.timezone.utc)
    return parsed.astimezone(_dt.timezone.utc)


def utcnow() -> _dt.datetime:
    return _dt.datetime.now(_dt.timezone.utc)


def age_in_days(when: _dt.datetime, now: _dt.datetime) -> float:
    return (now - when).total_seconds() / 86400.0


def recency_score(age_days: float) -> int:
    """100 at age 0, decaying linearly to 0 at SCORE_FLOOR_DAYS."""
    clamped = min(max(age_days, 0.0), float(SCORE_FLOOR_DAYS))
    return int(round(100.0 * (SCORE_FLOOR_DAYS - clamped) / SCORE_FLOOR_DAYS))


# Emoji bases and joiners: VS16 (U+FE0F) and ZWJ (U+200D) inside
# genuine emoji sequences are legitimate text, not filter evasion.
# They are exempt from the guard's hidden-character check only when
# they sit between emoji-range codepoints (or a keycap); ZWJ between
# ASCII letters (k<ZWJ>ys) stays a violation, and bidi overrides are
# never exempt.
_EMOJI_BASE_RANGES = ((0x1F000, 0x1FAFF), (0x2190, 0x21FF), (0x2300, 0x23FF),
                      (0x25A0, 0x25FF), (0x2600, 0x27BF), (0x2B00, 0x2BFF))


def _is_emoji_base(ch: str) -> bool:
    cp = ord(ch)
    return any(lo <= cp <= hi for lo, hi in _EMOJI_BASE_RANGES)


def find_guard_violation_chars(text: str) -> list[int]:
    """Hidden characters for guard purposes: identical to
    find_control_chars except legitimate emoji joiners (VS16, ZWJ in
    emoji sequences, keycap variants) are exempt. Roasts full of
    emoji are the product; emoji must not be false positives."""
    seen: list[int] = []
    n = len(text)
    for i, ch in enumerate(text):
        if not _is_control(ch):
            continue
        cp = ord(ch)
        prev = text[i - 1] if i > 0 else ""
        nxt = text[i + 1] if i + 1 < n else ""
        if cp == 0xFE0F:
            prev_base = bool(prev) and _is_emoji_base(prev)
            next_ok = bool(nxt) and (ord(nxt) == 0x20E3 or _is_emoji_base(nxt))
            if prev_base or next_ok:
                continue
        elif cp == 0x200D:
            prev_ok = bool(prev) and (_is_emoji_base(prev) or ord(prev) == 0xFE0F)
            if prev_ok and bool(nxt) and _is_emoji_base(nxt):
                continue
        if cp not in seen:
            seen.append(cp)
    return seen


# Cyrillic/Greek lookalikes used to smuggle slurs past byte-exact
# patterns ("nіgger" with a Cyrillic і). Folding is applied ONLY to
# the copy of the text the guard patterns match against; reports and
# roasts still carry the original characters.
_HOMOGLYPHS = {
    0x0430: "a", 0x0410: "a", 0x03B1: "a", 0x0391: "a",
    0x0435: "e", 0x0415: "e", 0x03B5: "e", 0x0395: "e",
    0x043E: "o", 0x041E: "o", 0x03BF: "o", 0x039F: "o",
    0x0440: "p", 0x0420: "p", 0x03C1: "p", 0x03A1: "p",
    0x0441: "c", 0x0421: "c",
    0x0445: "x", 0x0425: "x", 0x03C7: "x", 0x03A7: "x",
    0x0443: "y", 0x0423: "y", 0x03C5: "y", 0x03A5: "y",
    0x0456: "i", 0x0406: "i", 0x03B9: "i", 0x0399: "i",
    0x0458: "j", 0x0408: "j",
    0x0455: "s", 0x0405: "s",
    0x03BA: "k", 0x039A: "k",
    0x03BD: "v", 0x039D: "v",
    0x04BB: "h", 0x04BA: "h",
}


def homoglyph_fold(text: str) -> str:
    return "".join(_HOMOGLYPHS.get(ord(ch), ch) for ch in text)


def _finite_in_range(value, lo: float, hi: float) -> bool:
    """True when value is a non-bool number, finite, and within
    [lo, hi]. Safe against absurdly large ints (math.isfinite itself
    raises OverflowError on int-too-large-for-float, which is exactly
    the hostile case)."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return False
    try:
        if not math.isfinite(value):
            return False
    except OverflowError:
        return False
    return lo <= value <= hi


def warn(stream, lineno: int, reason: str, state: dict) -> None:
    """Print a per-line skip warning, capped so hostile input cannot
    flood the terminal (resource-exhaustion hygiene)."""
    state["count"] += 1
    if state["count"] <= WARN_CAP:
        stream.write(f"{PROG}: line {lineno}: skipped ({reason})\n")
        if state["count"] == WARN_CAP:
            stream.write(f"{PROG}: warning cap reached; further skips silent\n")


def load_json_file(path: str, max_bytes: int, what: str):
    """Bounded, defensive JSON load. Returns (doc, None) on success or
    (None, error-message) on failure. Never raises for bad input."""
    try:
        if not os.path.isfile(path):
            return None, f"{what} file not found: {path}"
        size = os.path.getsize(path)
        if size > max_bytes:
            return None, (f"{what} file too large ({size} bytes > "
                          f"{max_bytes} bytes)")
        with open(path, "r", encoding="utf-8-sig") as fh:
            return json.load(fh), None
    except UnicodeDecodeError:
        return None, f"{what} file is not valid UTF-8: {path}"
    except json.JSONDecodeError as exc:
        return None, f"{what} file is not valid JSON ({exc.msg}): {path}"
    except RecursionError:
        # A hostile but size-legal file of nested brackets must fail
        # cleanly, not with a traceback.
        return None, f"{what} file is too deeply nested: {path}"
    except OSError as exc:
        return None, f"{what} file unreadable: {exc}"


# --------------------------------------------------------------------------
# compile: trend sightings JSONL -> trend pack (the evergreen core)
# --------------------------------------------------------------------------

def validate_sighting(obj, now: _dt.datetime):
    """Validate one decoded JSONL sighting record.

    Returns (entry, None) on success or (None, reason) on failure.
    Every field is bounds-checked and scrubbed; nothing from the wild
    web reaches the pack - or a lesson - unvalidated."""
    if not isinstance(obj, dict):
        return None, "record is not a JSON object"

    name = obj.get("name")
    if not isinstance(name, str):
        return None, "name missing or not a string"
    name = scrub(name)
    if not name:
        return None, "name empty after removing hidden characters"
    if len(name) > MAX_NAME_LEN:
        return None, f"name longer than {MAX_NAME_LEN} chars"

    kind = obj.get("kind")
    if kind not in KINDS:
        return None, f"kind must be one of {', '.join(KINDS)}"

    platform = obj.get("platform")
    if platform not in PLATFORMS:
        return None, f"platform must be one of {', '.join(PLATFORMS)}"

    summary = obj.get("summary")
    if not isinstance(summary, str):
        return None, "summary missing or not a string"
    summary = scrub(summary)
    if not summary:
        return None, "summary empty after removing hidden characters"
    if len(summary) > MAX_SUMMARY_LEN:
        return None, f"summary longer than {MAX_SUMMARY_LEN} chars"

    mechanism = obj.get("mechanism")
    if mechanism is not None:
        if not isinstance(mechanism, str):
            return None, "mechanism must be a string when present"
        mechanism = scrub(mechanism)
        if not mechanism:
            mechanism = None
        elif len(mechanism) > MAX_MECHANISM_LEN:
            return None, f"mechanism longer than {MAX_MECHANISM_LEN} chars"

    source_url = obj.get("source_url")
    if not isinstance(source_url, str):
        return None, "source_url missing or not a string"
    url = source_url.strip()
    if len(url) > MAX_URL_LEN:
        return None, f"source_url longer than {MAX_URL_LEN} chars"
    if any(_is_control(ch) for ch in url):
        return None, "source_url contains hidden characters"
    try:
        parts = urlsplit(url)
    except ValueError:
        return None, "source_url is not a valid URL"
    if parts.scheme not in ("http", "https"):
        return None, "source_url must be http(s)"
    host = parts.hostname
    if not host:
        return None, "source_url has no host"
    if any(ch.isspace() for ch in parts.netloc):
        return None, "source_url host contains whitespace"

    captured_raw = obj.get("captured_at")
    if not isinstance(captured_raw, str):
        return None, "captured_at missing or not a string (ISO 8601)"
    try:
        captured = parse_when(captured_raw)
    except ValueError:
        return None, "captured_at is not a valid ISO 8601 date/datetime"
    age = age_in_days(captured, now)
    if age < -FUTURE_TOLERANCE_DAYS:
        return None, "captured_at is too far in the future"
    if age > MAX_AGE_DAYS:
        return None, (f"captured_at older than {MAX_AGE_DAYS} days "
                      "(teach from evergreen formats, not stale trends)")

    entry = {
        "name": name,
        "kind": kind,
        "platform": platform,
        "summary": summary,
        "mechanism": mechanism,
        "source_url": url,
        "captured_at": captured_raw.strip(),
        "captured_dt": captured,
        "host": host.lower(),
    }
    return entry, None


def cmd_compile(args) -> int:
    now = utcnow() if args.now is None else parse_when(args.now)

    if not 1 <= args.max <= 200:
        print(f"{PROG}: --max must be between 1 and 200", file=sys.stderr)
        return 2

    if not os.path.isfile(args.sightings):
        print(f"{PROG}: sightings file not found: {args.sightings}", file=sys.stderr)
        return 2
    if args.out != "-" and os.path.abspath(args.out) == os.path.abspath(args.sightings):
        print(f"{PROG}: refusing to use the sightings file as output "
              f"(would destroy the input)", file=sys.stderr)
        return 2
    size = os.path.getsize(args.sightings)
    if size > MAX_INPUT_BYTES:
        print(f"{PROG}: sightings file too large ({size} bytes > {MAX_INPUT_BYTES}); "
              f"the agent should curate, not dump", file=sys.stderr)
        return 2

    try:
        # utf-8-sig: tolerate a BOM so the first sighting is not lost to
        # editors that add one.
        with open(args.sightings, "r", encoding="utf-8-sig") as fh:
            raw_lines = fh.readlines()
    except UnicodeDecodeError:
        print(f"{PROG}: sightings file is not valid UTF-8", file=sys.stderr)
        return 2
    if len(raw_lines) > MAX_INPUT_LINES:
        print(f"{PROG}: sightings file has more than {MAX_INPUT_LINES} lines", file=sys.stderr)
        return 2

    merged: dict[str, dict] = {}
    warn_state = {"count": 0}
    for lineno, raw in enumerate(raw_lines, start=1):
        if len(raw.encode("utf-8", errors="ignore")) > MAX_LINE_BYTES:
            print(f"{PROG}: line {lineno}: exceeds {MAX_LINE_BYTES}-byte line cap",
                  file=sys.stderr)
            return 2
        if "\x00" in raw:
            print(f"{PROG}: line {lineno}: NUL byte - refusing binary input",
                  file=sys.stderr)
            return 2
        line = raw.strip()
        if not line:
            continue
        try:
            obj = json.loads(line)
        except json.JSONDecodeError as exc:
            warn(sys.stderr, lineno, f"malformed JSON ({exc.msg})", warn_state)
            continue
        except RecursionError:
            warn(sys.stderr, lineno, "too deeply nested", warn_state)
            continue
        entry, reason = validate_sighting(obj, now)
        if entry is None:
            warn(sys.stderr, lineno, reason, warn_state)
            continue
        key = entry["name"].casefold()
        slot = merged.setdefault(key, {"best": entry, "hosts": set(), "sightings": 0})
        slot["sightings"] += 1
        slot["hosts"].add(entry["host"])
        if entry["captured_dt"] > slot["best"]["captured_dt"]:
            slot["best"] = entry

    if not merged:
        print(f"{PROG}: no valid sightings - the internet looks quiet today",
              file=sys.stderr)
        return 2

    trends = []
    for slot in merged.values():
        best = slot["best"]
        age = age_in_days(best["captured_dt"], now)
        trend = {
            "name": best["name"],
            "kind": best["kind"],
            "platform": best["platform"],
            "summary": best["summary"],
            "source_url": best["source_url"],
            "captured_at": best["captured_at"],
            "age_days": round(max(age, 0.0), 1),
            "recency_score": recency_score(age),
            "status": "confirmed" if len(slot["hosts"]) >= 2 else "emerging",
            "sightings": slot["sightings"],
        }
        if best["mechanism"]:
            trend["mechanism"] = best["mechanism"]
        trends.append(trend)
    trends.sort(key=lambda t: (-t["recency_score"], t["name"].casefold()))
    trends = trends[: args.max]

    as_of = max(slot["best"]["captured_dt"] for slot in merged.values()).date().isoformat()
    pack = {
        "schema": PACK_SCHEMA,
        "generated_at": now.isoformat(timespec="seconds"),
        "as_of": as_of,
        "trend_count": len(trends),
        "policy": {
            "fresh_within_days": FRESH_WITHIN_DAYS,
            "stale_after_days": STALE_AFTER_DAYS,
            "max_age_days": MAX_AGE_DAYS,
        },
        "trends": trends,
    }
    if args.pretty:
        payload = json.dumps(pack, indent=2, ensure_ascii=False,
                             allow_nan=False) + "\n"
    else:
        payload = json.dumps(pack, ensure_ascii=False, allow_nan=False) + "\n"

    if args.out == "-":
        sys.stdout.write(payload)
    else:
        out_path = os.path.abspath(args.out)
        if os.path.exists(out_path) and not args.force:
            print(f"{PROG}: output exists (use --force to overwrite): {args.out}",
                  file=sys.stderr)
            return 2
        out_dir = os.path.dirname(out_path) or "."
        fd, tmp_path = tempfile.mkstemp(prefix=".brainrot-", dir=out_dir)
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as fh:
                fh.write(payload)
            os.chmod(tmp_path, 0o644)   # mkstemp is 0600; packs are shared caches
            os.replace(tmp_path, out_path)
        except BaseException:
            if os.path.exists(tmp_path):
                os.unlink(tmp_path)
            raise

    skipped = warn_state["count"]
    print(f"{PROG}: compiled {len(trends)} trends "
          f"({len(merged)} distinct names, {skipped} lines skipped) -> {args.out}",
          file=sys.stderr)
    return 0


# --------------------------------------------------------------------------
# expiry: is the cached pack still teachable?
# --------------------------------------------------------------------------

def cmd_expiry(args) -> int:
    pack, err = load_json_file(args.pack, MAX_PACK_FILE_BYTES, "trend pack")
    if err:
        print(f"{PROG}: {err}", file=sys.stderr)
        return 2
    if not isinstance(pack, dict) or pack.get("schema") != PACK_SCHEMA:
        print(f"{PROG}: not a {PACK_SCHEMA} trend pack", file=sys.stderr)
        return 2
    as_of_raw = pack.get("as_of")
    if not isinstance(as_of_raw, str):
        print(f"{PROG}: pack has no as_of date", file=sys.stderr)
        return 2
    try:
        as_of = parse_when(as_of_raw)
        now = utcnow() if args.now is None else parse_when(args.now)
    except ValueError as exc:
        print(f"{PROG}: {exc}", file=sys.stderr)
        return 2
    # A pack dated in the future is tampered or clock-broken, not fresh.
    if age_in_days(as_of, now) < -FUTURE_TOLERANCE_DAYS:
        print(f"{PROG}: pack as_of is in the future ({as_of_raw}) - refusing",
              file=sys.stderr)
        return 2

    def _policy_int(value, default):
        # bool is a subclass of int - reject it explicitly.
        if isinstance(value, bool) or not isinstance(value, int):
            return default
        return value

    policy = pack.get("policy") if isinstance(pack.get("policy"), dict) else {}
    fresh_days = _policy_int(policy.get("fresh_within_days"), FRESH_WITHIN_DAYS)
    stale_days = _policy_int(policy.get("stale_after_days"), STALE_AFTER_DAYS)
    # Bound both values: a cached pack must not be able to declare itself
    # fresh for a billion days. Out-of-range policy falls back to defaults.
    if not 0 <= fresh_days <= 365 or not fresh_days <= stale_days <= 730:
        fresh_days, stale_days = FRESH_WITHIN_DAYS, STALE_AFTER_DAYS

    age = max(age_in_days(as_of, now), 0.0)
    status = "fresh" if age <= fresh_days else ("aging" if age <= stale_days else "stale")
    report = {
        "status": status,
        "age_days": round(age, 1),
        "as_of": as_of_raw,
        "stale_after_days": stale_days,
    }
    print(json.dumps(report, ensure_ascii=False))
    return 5 if status == "stale" else 0


# --------------------------------------------------------------------------
# plan: validate the curriculum before teaching starts
# --------------------------------------------------------------------------

def _scrublen(text, cap: int, label: str):
    """Scrub a required string field. Returns (value, None) or
    (None, reason). Rejects non-strings before scrubbing so hostile
    JSON types never reach the character iterator."""
    if isinstance(text, bool) or not isinstance(text, str):
        return None, f"{label} must be a string"
    value = scrub(text)
    if not value:
        return None, f"{label} empty after removing hidden characters"
    if len(value) > cap:
        return None, f"{label} longer than {cap} chars"
    return value, None


def validate_plan(doc):
    """Validate a curriculum plan document.

    Returns (plan, None) or (None, list-of-reasons). Mechanical gates
    only - pedagogical quality (are these objectives actually good?)
    is the agent's job, enforced by references/curriculum-protocol.md.
    """
    problems: list[str] = []
    if not isinstance(doc, dict):
        return None, ["plan is not a JSON object"]
    if doc.get("schema") != PLAN_SCHEMA:
        problems.append(f"schema must be {PLAN_SCHEMA}")

    topic, err = _scrublen(doc.get("topic") or "", MAX_TOPIC_LEN, "topic")
    if err:
        problems.append(err)

    depth = doc.get("depth")
    if depth not in DEPTHS:
        problems.append(f"depth must be one of {', '.join(DEPTHS)}")

    sessions = doc.get("sessions")
    if not isinstance(sessions, list) or not sessions:
        problems.append("sessions must be a non-empty list")
        sessions = []
    if len(sessions) > PLAN_SESSIONS_MAX:
        problems.append(f"more than {PLAN_SESSIONS_MAX} sessions")

    if depth == "quick" and len(sessions) > QUICK_SESSIONS_MAX:
        problems.append(
            f"depth 'quick' allows at most {QUICK_SESSIONS_MAX} sessions, "
            f"got {len(sessions)} - use 'lockin' for in-depth seasons")
    if depth == "lockin" and len(sessions) < LOCKIN_SESSIONS_MIN:
        problems.append(
            f"depth 'lockin' needs at least {LOCKIN_SESSIONS_MIN} sessions, "
            f"got {len(sessions)} - use 'quick' for the basics")

    adaptive = doc.get("adaptive")
    if adaptive is not None and not isinstance(adaptive, bool):
        problems.append("adaptive must be true or false")
    if adaptive is True and depth != "lockin":
        problems.append("adaptive extension is a lockin feature; "
                        "quick seasons are fixed by design")

    planned_at = doc.get("planned_at")
    if planned_at is not None:
        if not isinstance(planned_at, str):
            problems.append("planned_at must be an ISO 8601 string")
        else:
            try:
                when = parse_when(planned_at)
                if age_in_days(when, utcnow()) < -FUTURE_TOLERANCE_DAYS:
                    problems.append("planned_at is too far in the future")
            except ValueError:
                problems.append("planned_at is not a valid ISO 8601 date")

    # Learner context from clarifying questions: optional, but if an
    # entry exists it must be a bounded, scrubbed string ("skipped"
    # is a legitimate value - the user can always decline to answer).
    learner = doc.get("learner")
    if learner is not None:
        if not isinstance(learner, dict):
            problems.append("learner must be an object of answers")
        else:
            for key, value in learner.items():
                if not isinstance(key, str) or not key.strip():
                    problems.append("learner keys must be non-empty strings")
                    break
                if isinstance(value, bool) or not isinstance(value, (str, type(None))):
                    problems.append(f"learner['{key}'] must be a string or null")
                elif value is not None and len(scrub(value)) > MAX_ANSWER_NOTE_LEN:
                    problems.append(
                        f"learner['{key}'] longer than {MAX_ANSWER_NOTE_LEN} chars")

    seen_indices = set()
    for i, session in enumerate(sessions, start=1):
        where = f"sessions[{i}]"
        if not isinstance(session, dict):
            problems.append(f"{where}: not an object")
            continue
        index = session.get("index")
        if not isinstance(index, int) or isinstance(index, bool):
            problems.append(f"{where}: index must be an integer")
        else:
            if index != i:
                problems.append(
                    f"{where}: index is {index}, expected {i} "
                    "(sessions must be numbered sequentially from 1 - the "
                    "sequence IS the teaching order)")
            if index in seen_indices:
                problems.append(f"{where}: duplicate session index {index}")
            seen_indices.add(index)

        title, err = _scrublen(session.get("title") or "", MAX_TITLE_LEN,
                               f"{where}: title")
        if err:
            problems.append(err)

        objectives = session.get("objectives")
        if not isinstance(objectives, list) or not objectives:
            problems.append(f"{where}: objectives must be a non-empty list")
        else:
            if len(objectives) > MAX_OBJECTIVES:
                problems.append(f"{where}: more than {MAX_OBJECTIVES} objectives")
            for j, obj in enumerate(objectives, start=1):
                if isinstance(obj, bool) or not isinstance(obj, str):
                    problems.append(f"{where}: objective {j} must be a string")
                    continue
                value, err = _scrublen(obj, MAX_OBJECTIVE_LEN,
                                       f"{where}: objective {j}")
                if err:
                    problems.append(err)

        concepts = session.get("concepts")
        if concepts is not None:
            if not isinstance(concepts, list):
                problems.append(f"{where}: concepts must be a list")
            else:
                if len(concepts) > MAX_CONCEPTS:
                    problems.append(f"{where}: more than {MAX_CONCEPTS} concepts")
                for j, concept in enumerate(concepts, start=1):
                    if isinstance(concept, bool) or not isinstance(concept, str):
                        problems.append(f"{where}: concept {j} must be a string")
                        continue
                    value, err = _scrublen(concept, MAX_CONCEPT_LEN,
                                           f"{where}: concept {j}")
                    if err:
                        problems.append(err)

    if problems:
        return None, problems

    return {
        "schema": PLAN_SCHEMA,
        "topic": topic,
        "depth": depth,
        "adaptive": bool(adaptive),
        "session_count": len(sessions),
        "depth_label": "QUICK BRAINROT" if depth == "quick" else "FULL LOCK-IN",
    }, None


def cmd_plan(args) -> int:
    doc, err = load_json_file(args.plan, PLAN_MAX_BYTES, "curriculum plan")
    if err:
        print(f"{PROG}: {err}", file=sys.stderr)
        return 2
    summary, problems = validate_plan(doc)
    if problems:
        for problem in problems:
            print(f"{PROG}: plan invalid - {problem}", file=sys.stderr)
        print(f"{PROG}: curriculum rejected ({len(problems)} problem(s)); "
              f"fix the plan before teaching", file=sys.stderr)
        return 2
    summary["verdict"] = "plan ok - lock in"
    print(json.dumps(summary, indent=2, ensure_ascii=False))
    return 0


# --------------------------------------------------------------------------
# quiz: deterministic grading + roast tier assignment
# --------------------------------------------------------------------------

_LAZY_OPTION = re.compile(
    r"^\s*(all|none|both|neither)\s+(of\s+)?(the\s+above|these)\s*[.?!]?\s*$",
    re.IGNORECASE)


def validate_quiz(doc):
    """Validate an agent-authored quiz document.

    Returns (quiz, None) or (None, list-of-reasons). The quiz is model
    output: it is trusted exactly as much as any other untrusted
    input, which is to say structurally checked and nothing more.
    """
    problems: list[str] = []
    if not isinstance(doc, dict):
        return None, ["quiz is not a JSON object"]
    if doc.get("schema") != QUIZ_SCHEMA:
        problems.append(f"schema must be {QUIZ_SCHEMA}")

    quiz_id = doc.get("quiz_id")
    if not isinstance(quiz_id, str) or not scrub(quiz_id):
        problems.append("quiz_id missing or empty")
    else:
        quiz_id = scrub(quiz_id)
        if len(quiz_id) > 120:
            problems.append("quiz_id longer than 120 chars")

    topic, err = _scrublen(doc.get("topic") or "", MAX_TOPIC_LEN, "topic")
    if err:
        problems.append(err)

    session = doc.get("session")
    if not isinstance(session, dict):
        problems.append("session must be an object "
                        "({index, of, title} from the plan)")
    else:
        for field in ("index", "of"):
            value = session.get(field)
            if isinstance(value, bool) or not isinstance(value, int) or value < 1:
                problems.append(f"session.{field} must be a positive integer")
        if isinstance(session.get("index"), int) and isinstance(session.get("of"), int) \
                and not isinstance(session.get("index"), bool) \
                and not isinstance(session.get("of"), bool) \
                and session["index"] > session["of"]:
            problems.append("session.index is greater than session.of")
        title, err = _scrublen(session.get("title") or "", MAX_TITLE_LEN,
                               "session.title")
        if err:
            problems.append(err)

    questions = doc.get("questions")
    if not isinstance(questions, list):
        problems.append("questions must be a list")
        questions = []
    if not (QUIZ_MIN_QUESTIONS <= len(questions) <= QUIZ_MAX_QUESTIONS):
        problems.append(
            f"a quiz needs {QUIZ_MIN_QUESTIONS}-{QUIZ_MAX_QUESTIONS} questions, "
            f"got {len(questions)}")

    seen_qids = set()
    for i, question in enumerate(questions, start=1):
        where = f"questions[{i}]"
        if not isinstance(question, dict):
            problems.append(f"{where}: not an object")
            continue

        qid = question.get("id")
        if not isinstance(qid, str) or not scrub(qid):
            problems.append(f"{where}: id missing or empty")
        else:
            qid = scrub(qid)
            if len(qid) > 40:
                problems.append(f"{where}: id longer than 40 chars")
            if qid in seen_qids:
                problems.append(f"{where}: duplicate question id {qid!r}")
            seen_qids.add(qid)

        prompt, err = _scrublen(question.get("prompt") or "", MAX_PROMPT_LEN,
                                f"{where}: prompt")
        if err:
            problems.append(err)

        options = question.get("options")
        if not isinstance(options, list) or not 2 <= len(options) <= len(OPTION_KEYS):
            problems.append(f"{where}: options must be a list of 2-{len(OPTION_KEYS)} "
                            "entries")
            continue
        keys = []
        texts = set()
        for j, option in enumerate(options, start=1):
            owhere = f"{where}: option {j}"
            if not isinstance(option, dict):
                problems.append(f"{owhere}: not an object")
                continue
            key = option.get("key")
            if key not in OPTION_KEYS:
                problems.append(f"{owhere}: key must be one of "
                                f"{', '.join(OPTION_KEYS)}")
                continue
            if key in keys:
                problems.append(f"{owhere}: duplicate option key {key}")
            keys.append(key)
            text, err = _scrublen(option.get("text") or "", MAX_OPTION_LEN,
                                  f"{owhere}: text")
            if err:
                problems.append(err)
                continue
            if _LAZY_OPTION.match(text):
                problems.append(f"{owhere}: 'all/none of the above' options are "
                                "banned - every distractor must stand on its own")
            folded = text.casefold()
            if folded in texts:
                problems.append(f"{owhere}: duplicate option text "
                                f"(two keys saying the same thing is not a "
                                f"real choice)")
            texts.add(folded)

        answer = question.get("answer")
        if answer not in keys:
            problems.append(
                f"{where}: answer {answer!r} is not one of this question's "
                f"option keys {keys or '([] - options were invalid)'}")

        why = question.get("why")
        if not isinstance(why, str):
            problems.append(f"{where}: why is required (the repair text shown "
                            "when the learner misses the question)")
        else:
            why = scrub(why)
            if not why:
                problems.append(f"{where}: why empty after removing hidden "
                                "characters")
            elif len(why) > MAX_WHY_LEN:
                problems.append(f"{where}: why longer than {MAX_WHY_LEN} chars")

    if problems:
        return None, problems
    # Rebuild from scrubbed fields: the validator checks the scrubbed
    # projection, so the projection is what ships. Hidden characters
    # can never survive validation into the learner-facing result
    # (grading embeds these values verbatim).
    return {
        "schema": QUIZ_SCHEMA,
        "quiz_id": scrub(doc["quiz_id"]),
        "topic": scrub(doc["topic"]),
        "session": {
            "index": doc["session"]["index"],
            "of": doc["session"]["of"],
            "title": scrub(doc["session"]["title"]),
        },
        "questions": [
            {
                "id": scrub(q["id"]),
                "prompt": scrub(q["prompt"]),
                "options": [{"key": o["key"], "text": scrub(o["text"])}
                            for o in q["options"]],
                "answer": q["answer"],
                "why": scrub(q["why"]),
            }
            for q in doc["questions"]
        ],
    }, None


def _verdict(picked, correct_key):
    if picked is None:
        return "skipped"
    if not isinstance(picked, str):
        return "invalid"
    return "correct" if picked.strip().upper() == correct_key.upper() else "wrong"


def tier_for(correct: int, total: int) -> str:
    """Map a raw fraction to a roast tier. Boundaries are exact:
    100% -> untouchable, >=75 -> locked_in, >=50 -> mid, >=25 -> cooked,
    below that -> brainrot. Deterministic, tested at every edge."""
    if total <= 0:
        raise ValueError("total must be positive")
    if correct == total:
        return "untouchable"
    pct = 100.0 * correct / total
    if pct >= 75.0:
        return "locked_in"
    if pct >= 50.0:
        return "mid"
    if pct >= 25.0:
        return "cooked"
    return "brainrot"


def cmd_quiz(args) -> int:
    now = utcnow() if args.now is None else parse_when(args.now)
    quiz_doc, err = load_json_file(args.quiz, QUIZ_MAX_BYTES, "quiz")
    if err:
        print(f"{PROG}: {err}", file=sys.stderr)
        return 2
    quiz, problems = validate_quiz(quiz_doc)
    if problems:
        for problem in problems:
            print(f"{PROG}: quiz invalid - {problem}", file=sys.stderr)
        print(f"{PROG}: quiz rejected ({len(problems)} problem(s)); rewrite it "
              f"per references/quiz-protocol.md", file=sys.stderr)
        return 2

    answers_doc, err = load_json_file(args.answers, ANSWERS_MAX_BYTES, "answers")
    if err:
        print(f"{PROG}: {err}", file=sys.stderr)
        return 2
    if not isinstance(answers_doc, dict):
        print(f"{PROG}: answers file must be a JSON object", file=sys.stderr)
        return 2
    if answers_doc.get("quiz_id") != quiz["quiz_id"]:
        print(f"{PROG}: answers are for quiz {answers_doc.get('quiz_id')!r}, "
              f"but this quiz is {quiz['quiz_id']!r} - mismatched pair",
              file=sys.stderr)
        return 2
    raw_answers = answers_doc.get("answers")
    if raw_answers is None:
        raw_answers = {}
    if not isinstance(raw_answers, dict):
        print(f"{PROG}: 'answers' must be an object of "
              "{question_id: option_key|null}", file=sys.stderr)
        return 2

    known_qids = {q["id"] for q in quiz["questions"]}
    unknown = [k for k in raw_answers if k not in known_qids]
    if unknown:
        print(f"{PROG}: answers reference unknown question ids: "
              f"{', '.join(sorted(map(str, unknown))[:5])}", file=sys.stderr)
        return 2

    correct_count = 0
    skipped_count = 0
    invalid_count = 0
    per_question = []
    review = []
    for question in quiz["questions"]:
        qid = question["id"]
        picked = raw_answers.get(qid)
        # A non-string, non-null pick (numbers, lists, objects) is an
        # invalid answer: it counts as wrong, it never crashes grading.
        if picked is not None and (isinstance(picked, bool)
                                   or not isinstance(picked, str)):
            verdict = "invalid"
        else:
            verdict = _verdict(picked, question["answer"])
        if verdict == "correct":
            correct_count += 1
        if verdict == "skipped":
            skipped_count += 1
        if verdict == "invalid":
            invalid_count += 1
        if verdict != "correct":
            review.append({"id": qid, "prompt": question["prompt"],
                           "correct_answer": question["answer"]})
        entry = {
            "id": qid,
            "prompt": question["prompt"],
            "picked": picked if isinstance(picked, str) else None,
            "verdict": verdict,
        }
        if verdict != "correct":
            entry["correct_answer"] = question["answer"]
            entry["why"] = question["why"]
        per_question.append(entry)

    total = len(quiz["questions"])
    tier = tier_for(correct_count, total)
    score_pct = round(100.0 * correct_count / total, 1)
    result = {
        "schema": RESULT_SCHEMA,
        "quiz_id": quiz["quiz_id"],
        "topic": quiz["topic"],
        "session": quiz["session"],
        "graded_at": now.isoformat(timespec="seconds"),
        "total": total,
        "correct": correct_count,
        "skipped": skipped_count,
        "invalid": invalid_count,
        "score_pct": score_pct,
        "tier": tier,
        "tier_label": TIERS[tier],
        "per_question": per_question,
        "roast_brief": {
            "target": "answers",
            "guidance": TIER_GUIDANCE[tier],
            "review": review,
            "rules": [
                "Roast the ANSWER and the choice, never identity, "
                "appearance, income, family or ability.",
                "Run every roast through `brainrot.py guard` before the "
                "learner sees it (block/exit 10 means rewrite).",
                "Honor the wellbeing override in references/dark-mode.md "
                "above every other rule.",
            ],
        },
    }
    payload = json.dumps(result, indent=2, ensure_ascii=False,
                        allow_nan=False) + "\n"
    if args.out == "-":
        sys.stdout.write(payload)
    else:
        out_path = os.path.abspath(args.out)
        if os.path.exists(out_path) and not args.force:
            print(f"{PROG}: output exists (use --force to overwrite): {args.out}",
                  file=sys.stderr)
            return 2
        out_dir = os.path.dirname(out_path) or "."
        fd, tmp_path = tempfile.mkstemp(prefix=".brainrot-", dir=out_dir)
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as fh:
                fh.write(payload)
            os.chmod(tmp_path, 0o644)
            os.replace(tmp_path, out_path)
        except BaseException:
            if os.path.exists(tmp_path):
                os.unlink(tmp_path)
            raise

    print(f"{PROG}: graded {quiz['quiz_id']}: {correct_count}/{total} "
          f"({score_pct}%) - tier: {TIERS[tier]}", file=sys.stderr)
    return 0


# --------------------------------------------------------------------------
# guard: roast / lesson text -> verdict
# --------------------------------------------------------------------------

class _ConfigError(Exception):
    pass


# Heuristic detectors for catastrophic-backtracking shapes: nested
# quantifiers like (a+)+ AND alternation-with-repetition like (a|aa)+
# where one alternative is a prefix of another. A trailing ? is fine
# (an optional group matches at most once); the killers are + * {.
# Imperfect by design and biased toward rejection: a false positive
# only asks the pattern author to rewrite; a false negative hangs the
# guard.
_NESTED_QUANTIFIER = re.compile(r"\([^()]*[+*{][^()]*\)[+*{?]")
_ALT_OVERLAP_QUANTIFIER = re.compile(r"\([^()]*\|[^()]*\)[+*{]")
MAX_PATTERN_LEN = 400


def load_patterns(path: str):
    """Load and compile the guard pattern file. Failures raise
    _ConfigError BEFORE any text is judged: an unreadable rulebook must
    never produce a 'pass'. Pattern files are TRUSTED configuration -
    keep them small, reviewed, and local."""
    try:
        if os.path.getsize(path) > MAX_PATTERN_FILE_BYTES:
            raise _ConfigError(
                f"pattern file too large (> {MAX_PATTERN_FILE_BYTES} bytes)")
        with open(path, "r", encoding="utf-8-sig") as fh:
            doc = json.load(fh)
    except FileNotFoundError:
        raise _ConfigError(f"pattern file not found: {path}")
    except OSError as exc:
        raise _ConfigError(f"pattern file unreadable: {exc}")
    except (json.JSONDecodeError, UnicodeDecodeError) as exc:
        raise _ConfigError(f"pattern file is not valid UTF-8 JSON: {exc}")
    if not isinstance(doc, dict) or not isinstance(doc.get("block"), list) \
            or not isinstance(doc.get("review"), list):
        raise _ConfigError(
            f"pattern file must be {PATTERNS_SCHEMA}: "
            '{"version": 1, "block": [...], "review": [...]}')
    if doc.get("version") != 1:
        raise _ConfigError(f"unsupported pattern file version: {doc.get('version')!r} "
                           f"(expected 1)")
    if len(doc["block"]) > MAX_RULES_PER_TIER or len(doc["review"]) > MAX_RULES_PER_TIER:
        raise _ConfigError(f"more than {MAX_RULES_PER_TIER} rules in a tier")

    def compile_tier(entries, tier):
        compiled = []
        for i, item in enumerate(entries):
            if isinstance(item, str):
                rule_id, pattern = f"{tier}-{i + 1}", item
            elif isinstance(item, dict) and isinstance(item.get("pattern"), str) \
                    and isinstance(item.get("id"), str) and item["id"]:
                rule_id, pattern = item["id"], item["pattern"]
            else:
                raise _ConfigError(
                    f'{tier}[{i}] must be "regex" or {{"id": "...", "pattern": "regex"}}')
            if not pattern.strip():
                raise _ConfigError(f'{tier}[{i}] rule "{rule_id}": empty pattern')
            if len(pattern) > MAX_PATTERN_LEN:
                raise _ConfigError(f'{tier}[{i}] rule "{rule_id}": pattern '
                                   f'longer than {MAX_PATTERN_LEN} chars')
            if _NESTED_QUANTIFIER.search(pattern) or \
                    _ALT_OVERLAP_QUANTIFIER.search(pattern):
                raise _ConfigError(
                    f'{tier}[{i}] rule "{rule_id}": nested-quantifier or '
                    f"overlapping-alternation shape (possible catastrophic "
                    f"backtracking) - rewrite the pattern")
            try:
                compiled.append((rule_id, re.compile(pattern, re.IGNORECASE)))
            except re.error as exc:
                raise _ConfigError(f'{tier}[{i}] rule "{rule_id}" has invalid regex: {exc}')
        return compiled

    return compile_tier(doc["block"], "block"), compile_tier(doc["review"], "review")


def read_guard_text(args) -> str:
    """Read exactly one text source. Returns '' after printing an error
    when the invocation is wrong (the caller turns that into exit 2)."""
    picked = [name for name, on in (("TEXT", args.text is not None),
                                    ("--file", args.file is not None),
                                    ("--stdin", args.stdin)) if on]
    if not picked:
        print(f"{PROG}: provide TEXT, --file PATH or --stdin", file=sys.stderr)
        return ""
    if len(picked) > 1:
        print(f"{PROG}: provide only one of TEXT, --file, --stdin (got "
              f"{', '.join(picked)})", file=sys.stderr)
        return ""
    if args.stdin:
        return sys.stdin.read(GUARD_MAX_TEXT + 1)
    if args.text is not None:
        return args.text
    try:
        # utf-8-sig: a BOM from a Windows editor is not a hidden-character
        # attack; bounded read so a huge file cannot be fully loaded.
        with open(args.file, "r", encoding="utf-8-sig") as fh:
            return fh.read(GUARD_MAX_TEXT + 1)
    except FileNotFoundError:
        print(f"{PROG}: text file not found: {args.file}", file=sys.stderr)
        return ""
    except UnicodeDecodeError:
        print(f"{PROG}: text file is not valid UTF-8", file=sys.stderr)
        return ""


def cmd_guard(args) -> int:
    text = read_guard_text(args)
    if not text or not text.strip():
        if args.text is not None or args.file is not None or args.stdin:
            print(f"{PROG}: empty text - nothing to guard", file=sys.stderr)
        return 2
    if len(text) > GUARD_MAX_TEXT:
        print(f"{PROG}: text exceeds {GUARD_MAX_TEXT} chars - split the lesson up",
              file=sys.stderr)
        return 2

    default_path = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                                DEFAULT_PATTERNS_FILE)
    patterns_path = args.patterns or default_path
    try:
        block_rules, review_rules = load_patterns(patterns_path)
    except _ConfigError as exc:
        print(f"{PROG}: {exc}", file=sys.stderr)
        return 2

    violations: list[dict] = []

    # Hidden-character detection is emoji-aware (see
    # find_guard_violation_chars); pattern matching runs against a
    # homoglyph-folded copy so lookalike-letter tricks cannot slip
    # slurs past byte-exact patterns.
    hidden = find_guard_violation_chars(text)
    if hidden:
        cps = ", ".join(f"U+{cp:04X}" for cp in hidden[:8])
        violations.append({
            "tier": "block",
            "rule": "hidden_characters",
            "detail": f"hidden/bidi control characters present ({cps})",
        })

    folded = homoglyph_fold(text)
    for tier, rules in (("block", block_rules), ("review", review_rules)):
        for rule_id, pattern in rules:
            match = pattern.search(folded)
            if match:
                violations.append({
                    "tier": tier,
                    "rule": rule_id,
                    "span": [match.start(), match.end()],
                    "excerpt": match.group(0)[:40],
                })

    has_block = any(v["tier"] == "block" for v in violations)
    has_review = any(v["tier"] == "review" for v in violations)
    verdict = "block" if has_block else ("review" if has_review else "pass")
    report = {"verdict": verdict, "ok": verdict == "pass", "violations": violations}
    print(json.dumps(report, indent=2, ensure_ascii=False))
    return {"pass": 0, "review": 11, "block": 10}[verdict]


# --------------------------------------------------------------------------
# record / report: the opt-in local transcript
# --------------------------------------------------------------------------

def _result_to_log_entry(result: dict, recorded_at: _dt.datetime) -> dict:
    """Project a graded result down to the minimal, scrubbed fields the
    transcript keeps. The transcript stores what was learned and how it
    went - never learner names, never roast text, never source URLs."""
    session = result.get("session") if isinstance(result.get("session"), dict) else {}
    entry = {
        "schema": LOG_SCHEMA,
        "recorded_at": recorded_at.isoformat(timespec="seconds"),
        "topic": scrub(str(result.get("topic") or ""))[:MAX_TOPIC_LEN],
        "session_index": session.get("index"),
        "session_title": scrub(str(session.get("title") or ""))[:MAX_TITLE_LEN],
        "quiz_id": scrub(str(result.get("quiz_id") or ""))[:120],
        "correct": result.get("correct"),
        "total": result.get("total"),
        "score_pct": result.get("score_pct"),
        "tier": result.get("tier"),
    }
    return entry


def cmd_record(args) -> int:
    result, err = load_json_file(args.result, QUIZ_MAX_BYTES, "quiz result")
    if err:
        print(f"{PROG}: {err}", file=sys.stderr)
        return 2
    if not isinstance(result, dict) or result.get("schema") != RESULT_SCHEMA:
        print(f"{PROG}: not a {RESULT_SCHEMA} quiz result", file=sys.stderr)
        return 2
    for field in ("correct", "total", "score_pct", "tier"):
        if result.get(field) is None:
            print(f"{PROG}: quiz result is missing {field} - grade it with "
                  f"`quiz` first", file=sys.stderr)
            return 2
    tier = result.get("tier")
    if tier not in TIERS:
        print(f"{PROG}: result tier {tier!r} is not one of {', '.join(TIERS)}",
              file=sys.stderr)
        return 2
    # Numbers must be sane: a result file is untrusted input, and a
    # forged "correct: 10 of 5" or an Infinity/NaN score must never
    # reach the transcript (it would corrupt reports and strict JSON
    # consumers downstream).
    correct, total, score = (result.get("correct"), result.get("total"),
                            result.get("score_pct"))
    bad_int = lambda v: isinstance(v, bool) or not isinstance(v, int)
    if bad_int(correct) or bad_int(total) or total < 1 \
            or correct < 0 or correct > total:
        print(f"{PROG}: result numbers are not sane "
              f"(need integers, 0 <= correct <= total, total >= 1; "
              f"got correct={correct!r}, total={total!r})", file=sys.stderr)
        return 2
    if isinstance(score, bool) or not _finite_in_range(score, 0, 100):
        print(f"{PROG}: score_pct must be a finite number between 0 and "
              f"100 (got {score!r})", file=sys.stderr)
        return 2

    entry = _result_to_log_entry(result, utcnow())

    log_path = os.path.abspath(args.log)
    if os.path.abspath(args.result) == log_path:
        print(f"{PROG}: refusing to use the result file as the transcript "
              f"(would destroy the input)", file=sys.stderr)
        return 2

    existing_lines = 0
    if os.path.exists(log_path):
        size = os.path.getsize(log_path)
        if size > LOG_MAX_BYTES:
            print(f"{PROG}: transcript too large ({size} bytes > {LOG_MAX_BYTES}); "
                  f"archive it and start a fresh one", file=sys.stderr)
            return 2
        try:
            with open(log_path, "r", encoding="utf-8-sig") as fh:
                existing_lines = sum(1 for line in fh if line.strip())
        except OSError as exc:
            print(f"{PROG}: transcript unreadable: {exc}", file=sys.stderr)
            return 2
        if existing_lines >= LOG_MAX_LINES:
            print(f"{PROG}: transcript already holds {existing_lines} records "
                  f"(cap {LOG_MAX_LINES}); archive it and start a fresh one",
                  file=sys.stderr)
            return 2

    line = json.dumps(entry, ensure_ascii=False, allow_nan=False) + "\n"
    try:
        # Append-only: the transcript is a log, never rewritten in place.
        with open(log_path, "a", encoding="utf-8") as fh:
            fh.write(line)
    except OSError as exc:
        print(f"{PROG}: cannot write transcript: {exc}", file=sys.stderr)
        return 2

    print(f"{PROG}: recorded {entry['quiz_id']} "
          f"({entry['correct']}/{entry['total']}, tier {entry['tier']}) "
          f"-> {args.log}", file=sys.stderr)
    return 0


def cmd_report(args) -> int:
    log_path = os.path.abspath(args.log)
    if not os.path.isfile(log_path):
        print(f"{PROG}: transcript not found: {args.log} "
              f"(nothing recorded yet - see `record`)", file=sys.stderr)
        return 2
    size = os.path.getsize(log_path)
    if size > LOG_MAX_BYTES:
        print(f"{PROG}: transcript too large ({size} bytes > {LOG_MAX_BYTES})",
              file=sys.stderr)
        return 2
    try:
        with open(log_path, "r", encoding="utf-8-sig") as fh:
            raw_lines = fh.readlines()
    except (OSError, UnicodeDecodeError) as exc:
        print(f"{PROG}: transcript unreadable: {exc}", file=sys.stderr)
        return 2
    if len(raw_lines) > LOG_MAX_LINES * 2:
        print(f"{PROG}: transcript line count exceeds sane bounds "
              f"({len(raw_lines)} lines)", file=sys.stderr)
        return 2

    records = []
    warn_state = {"count": 0}
    for lineno, raw in enumerate(raw_lines, start=1):
        line = raw.strip()
        if not line:
            continue
        try:
            obj = json.loads(line)
        except json.JSONDecodeError as exc:
            warn(sys.stderr, lineno, f"malformed JSON ({exc.msg})", warn_state)
            continue
        except RecursionError:
            warn(sys.stderr, lineno, "too deeply nested", warn_state)
            continue
        if not isinstance(obj, dict) or obj.get("schema") != LOG_SCHEMA:
            warn(sys.stderr, lineno, "not a brainrot-academy/log@1 record", warn_state)
            continue
        records.append(obj)

    if not records:
        print(f"{PROG}: transcript holds no valid records", file=sys.stderr)
        return 2

    by_topic: dict[str, list] = {}
    for record in records:
        topic = str(record.get("topic") or "(untitled topic)")
        by_topic.setdefault(topic, []).append(record)

    summary = {"transcript": args.log, "sessions": len(records), "topics": []}
    print(f"Brainrot Academy transcript - {args.log}")
    print(f"{'#':>3}  {'topic':<28.28} {'session':<8.8} {'score':>6}  tier")
    for n, record in enumerate(records, start=1):
        title = str(record.get("session_title") or "")
        index = record.get("session_index")
        print(f"{n:>3}  {str(record.get('topic') or '')[:28]:<28.28} "
              f"{title[:8]:<8.8} {str(record.get('score_pct')) + '%':>6}  "
              f"{record.get('tier')}")
    print("-" * 60)
    for topic, entries in sorted(by_topic.items()):
        scores = [e.get("score_pct") for e in entries
                  if _finite_in_range(e.get("score_pct"), 0, 100)]
        if scores:
            avg = round(sum(scores) / len(scores), 1)
            summary["topics"].append({
                "topic": topic,
                "sessions": len(entries),
                "avg_score_pct": avg,
                "last_tier": entries[-1].get("tier"),
            })
            print(f"  {topic[:40]:<40.40} {len(entries)} session(s), "
                  f"avg {avg}%")
    print(json.dumps(summary, indent=2, ensure_ascii=False))
    return 0


# --------------------------------------------------------------------------
# selfcheck: engine invariants (used by CI)
# --------------------------------------------------------------------------

def cmd_selfcheck(args) -> int:
    checks = 0

    # 1. The shipped pattern file must load and compile.
    default_path = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                                DEFAULT_PATTERNS_FILE)
    try:
        block_rules, review_rules = load_patterns(default_path)
    except _ConfigError as exc:
        print(f"{PROG}: selfcheck FAIL - default patterns: {exc}", file=sys.stderr)
        return 1
    checks += 1

    # 2. Recency scoring must be monotonic non-increasing with age.
    samples = [0, 1, FRESH_WITHIN_DAYS, STALE_AFTER_DAYS, SCORE_FLOOR_DAYS - 1,
               SCORE_FLOOR_DAYS, MAX_AGE_DAYS]
    scores = [recency_score(float(a)) for a in samples]
    if any(later > earlier for earlier, later in zip(scores, scores[1:])):
        print(f"{PROG}: selfcheck FAIL - recency score not monotonic: {scores}",
              file=sys.stderr)
        return 1
    if scores[0] != 100 or scores[-1] != 0:
        print(f"{PROG}: selfcheck FAIL - score bounds wrong: {scores}", file=sys.stderr)
        return 1
    checks += 1

    # 3. Invisible-character scrubbing and detection must cover the
    #    evasion codepoints (soft hyphen, word joiner, Arabic letter
    #    mark, variation selectors), not just the obvious bidi range.
    if scrub("in\u202Enocent\u202C lesson") != "innocent lesson":
        print(f"{PROG}: selfcheck FAIL - bidi scrub broken", file=sys.stderr)
        return 1
    if find_control_chars("a\u200Bb\u202Ec") != [0x200B, 0x202E]:
        print(f"{PROG}: selfcheck FAIL - control char detection broken", file=sys.stderr)
        return 1
    for sneaky in ("\u00AD", "\u2060", "\u061C", "\uFE0F", "\u2064"):
        if not find_control_chars(f"k{sneaky}ys"):
            print(f"{PROG}: selfcheck FAIL - evasion codepoint U+{ord(sneaky):04X} "
                  f"not detected", file=sys.stderr)
            return 1
        if scrub(f"k{sneaky}ys") != "kys":
            print(f"{PROG}: selfcheck FAIL - evasion codepoint U+{ord(sneaky):04X} "
                  f"not scrubbed", file=sys.stderr)
            return 1
    checks += 1

    # 4. Synthetic guard patterns must block/pass as expected (proves
    #    the guard pipeline end-to-end without spicy fixtures).
    with tempfile.TemporaryDirectory() as tmp:
        pat = os.path.join(tmp, "p.json")
        with open(pat, "w", encoding="utf-8") as fh:
            json.dump({"version": 1,
                       "block": [{"id": "synthetic-block", "pattern": "BLOCKMETOKEN"}],
                       "review": [{"id": "synthetic-review", "pattern": "REVIEWTOKEN"}]},
                      fh)
        try:
            block2, review2 = load_patterns(pat)
        except _ConfigError as exc:
            print(f"{PROG}: selfcheck FAIL - synthetic patterns: {exc}",
                  file=sys.stderr)
            return 1
        text_ok = "a perfectly normal punchline about databases"
        text_bad = "this contains BLOCKMETOKEN quietly"
        if not any(p.search(text_bad) for _, p in block2):
            print(f"{PROG}: selfcheck FAIL - block pattern did not match",
                  file=sys.stderr)
            return 1
        if any(p.search(text_ok) for _, p in block2 + review2):
            print(f"{PROG}: selfcheck FAIL - clean text flagged", file=sys.stderr)
            return 1
        # Overlapping-alternation quantifiers like (a|aa)+ are the
        # classic silent ReDoS shape - they must be rejected at load.
        evil = os.path.join(tmp, "evil.json")
        with open(evil, "w", encoding="utf-8") as fh:
            json.dump({"version": 1,
                       "block": [{"id": "redos", "pattern": "(a|aa)+x"}],
                       "review": []}, fh)
        try:
            load_patterns(evil)
            print(f"{PROG}: selfcheck FAIL - (a|aa)+ pattern accepted",
                  file=sys.stderr)
            return 1
        except _ConfigError:
            pass
        checks += 1

    # 5. Roast tier boundaries must be exact at every edge.
    expected = [
        ((5, 5), "untouchable"), ((4, 5), "locked_in"),
        ((3, 4), "locked_in"), ((2, 4), "mid"),
        ((4, 8), "mid"), ((2, 8), "cooked"),
        ((1, 4), "cooked"), ((0, 5), "brainrot"),
        ((1, 10), "brainrot"), ((2, 10), "brainrot"),
        ((3, 10), "cooked"), ((5, 10), "mid"), ((8, 10), "locked_in"),
    ]
    for (correct, total), want_tier in expected:
        got = tier_for(correct, total)
        if got != want_tier:
            print(f"{PROG}: selfcheck FAIL - tier_for({correct}, {total}) = "
                  f"{got!r}, expected {want_tier!r}", file=sys.stderr)
            return 1
    checks += 1

    # 6. The plan validator must enforce the depth contract.
    base_session = {"index": 1, "title": "Foundations",
                    "objectives": ["Get the core idea"]}
    quick_plan = {"schema": PLAN_SCHEMA, "topic": "T", "depth": "quick",
                  "sessions": [dict(base_session)]}
    _, problems = validate_plan(quick_plan)
    if problems:
        print(f"{PROG}: selfcheck FAIL - valid quick plan rejected: {problems}",
              file=sys.stderr)
        return 1
    bloated = dict(quick_plan, sessions=[dict(base_session, index=i)
                                         for i in range(1, 5)])
    _, problems = validate_plan(bloated)
    if not any("quick" in p for p in problems):
        print(f"{PROG}: selfcheck FAIL - 4-session quick plan not rejected",
              file=sys.stderr)
        return 1
    shallow_lockin = {"schema": PLAN_SCHEMA, "topic": "T", "depth": "lockin",
                      "sessions": [dict(base_session, index=i) for i in (1, 2, 3)]}
    _, problems = validate_plan(shallow_lockin)
    if not any("lockin" in p for p in problems):
        print(f"{PROG}: selfcheck FAIL - 3-session lockin plan not rejected",
              file=sys.stderr)
        return 1
    checks += 1

    # 7. The quiz validator must reject the classic authoring failures.
    def question(n, **overrides):
        q = {"id": f"q{n}", "prompt": f"What is {n}+1?",
             "options": [{"key": "A", "text": "odd"}, {"key": "B", "text": "even"}],
             "answer": "A", "why": "Counting."}
        q.update(overrides)
        return q

    def quiz_doc(questions):
        return {"schema": QUIZ_SCHEMA, "quiz_id": "x", "topic": "T",
                "session": {"index": 1, "of": 4, "title": "S"},
                "questions": questions}

    _, problems = validate_quiz(quiz_doc([question(i) for i in range(1, 6)]))
    if problems:
        print(f"{PROG}: selfcheck FAIL - valid quiz rejected: {problems}",
              file=sys.stderr)
        return 1
    lazy = question(1, options=[{"key": "A", "text": "All of the above"},
                                 {"key": "B", "text": "even"}], answer="B")
    _, problems = validate_quiz(quiz_doc([lazy] + [question(i) for i in range(2, 6)]))
    if not any("above" in p for p in problems):
        print(f"{PROG}: selfcheck FAIL - 'all of the above' option accepted",
              file=sys.stderr)
        return 1
    dupkey = question(1, options=[{"key": "A", "text": "odd"},
                                   {"key": "A", "text": "even"}], answer="A")
    _, problems = validate_quiz(quiz_doc([dupkey] + [question(i) for i in range(2, 6)]))
    if not any("duplicate option key" in p for p in problems):
        print(f"{PROG}: selfcheck FAIL - duplicate option key accepted",
              file=sys.stderr)
        return 1
    checks += 1

    # 8. Guard emoji awareness: real emoji sequences (VS16, ZWJ
    #    joins) are legitimate roast material, ASCII-adjacent
    #    zero-widths are not, and homoglyph folding maps lookalikes.
    emoji_ok = [
        "I \u2764\uFE0F this answer",
        "you brought \U0001F468\u200D\U0001F469\u200D\U0001F467\u200D\U0001F466 energy",
        "\U0001F3F3\uFE0F\u200D\U0001F308 coded",
        "\u231B\uFE0F waiting",
    ]
    for ok_text in emoji_ok:
        if find_guard_violation_chars(ok_text):
            print(f"{PROG}: selfcheck FAIL - legitimate emoji sequence "
                  f"flagged: {ok_text!r}", file=sys.stderr)
            return 1
    for bad_text in ("k\u200Dys", "k\u2060ys", "in\u202Enocent\u202C"):
        if not find_guard_violation_chars(bad_text):
            print(f"{PROG}: selfcheck FAIL - evasion sequence not flagged: "
                  f"{bad_text!r}", file=sys.stderr)
            return 1
    if homoglyph_fold("n\u0456gger") != "nigger":
        print(f"{PROG}: selfcheck FAIL - homoglyph fold broken", file=sys.stderr)
        return 1
    checks += 1

    print(f"{PROG}: selfcheck OK ({checks} invariant groups, "
          f"{len(block_rules)} block / {len(review_rules)} review rules loaded)",
          file=sys.stderr)
    return 0


# --------------------------------------------------------------------------
# CLI
# --------------------------------------------------------------------------

def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog=PROG,
        description="Brainrot Academy engine - learn anything through current "
                    "memes, get graded, get roasted. Offline, zero "
                    "dependencies, never touches the network.")
    sub = parser.add_subparsers(dest="command", required=True)

    p_plan = sub.add_parser(
        "plan", help="validate a curriculum plan (depth rules, sequencing)")
    p_plan.add_argument("plan", help="path to a curriculum plan JSON file")
    p_plan.set_defaults(func=cmd_plan)

    p_compile = sub.add_parser(
        "compile", help="compile trend sightings (JSONL) into a freshness-scored pack")
    p_compile.add_argument("sightings", help="path to sightings JSONL file")
    p_compile.add_argument("-o", "--out", required=True,
                           help="output pack path, or '-' for stdout")
    p_compile.add_argument("--force", action="store_true",
                           help="overwrite an existing output file")
    p_compile.add_argument("--max", type=int, default=50,
                           help="cap on trends in the pack (1-200, default 50)")
    p_compile.add_argument("--pretty", action="store_true", help="indent the output JSON")
    p_compile.add_argument("--now", default=None,
                           help="pin 'now' (ISO 8601) for reproducible compiles")
    p_compile.set_defaults(func=cmd_compile)

    p_expiry = sub.add_parser(
        "expiry", help="check whether a cached trend pack is fresh, aging or stale")
    p_expiry.add_argument("pack", help="path to a trend pack JSON file")
    p_expiry.add_argument("--now", default=None,
                          help="pin 'now' (ISO 8601) for reproducible checks")
    p_expiry.set_defaults(func=cmd_expiry)

    p_quiz = sub.add_parser(
        "quiz", help="grade an MCQ quiz against the learner's answers")
    p_quiz.add_argument("quiz", help="path to the quiz JSON file")
    p_quiz.add_argument("answers", help="path to the answers JSON file")
    p_quiz.add_argument("-o", "--out", default="-",
                        help="write the graded result to a file instead of stdout")
    p_quiz.add_argument("--force", action="store_true",
                        help="overwrite an existing output file")
    p_quiz.add_argument("--now", default=None,
                        help="pin the grading clock (ISO 8601) for reproducible "
                             "results")
    p_quiz.set_defaults(func=cmd_quiz)

    p_guard = sub.add_parser(
        "guard", help="check roast/lesson text against the dark-mode safety backstop")
    p_guard.add_argument("text", nargs="?", default=None, help="roast or lesson text")
    p_guard.add_argument("--file", default=None, help="read text from a file")
    p_guard.add_argument("--stdin", action="store_true", help="read text from stdin")
    p_guard.add_argument("--patterns", default=None,
                         help="custom guard pattern file (default: guard_patterns.json)")
    p_guard.set_defaults(func=cmd_guard)

    p_record = sub.add_parser(
        "record", help="append a graded result to the local transcript (opt-in)")
    p_record.add_argument("result", help="path to a graded quiz-result JSON file")
    p_record.add_argument("-o", "--log", required=True,
                          help="transcript JSONL path to append to")
    p_record.set_defaults(func=cmd_record)

    p_report = sub.add_parser(
        "report", help="summarize the local transcript")
    p_report.add_argument("log", help="path to the transcript JSONL file")
    p_report.set_defaults(func=cmd_report)

    p_self = sub.add_parser("selfcheck", help="run engine invariants (used by CI)")
    p_self.set_defaults(func=cmd_selfcheck)

    return parser


def main(argv=None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        return args.func(args)
    except _ConfigError as exc:
        print(f"{PROG}: {exc}", file=sys.stderr)
        return 2
    except ValueError as exc:
        print(f"{PROG}: {exc}", file=sys.stderr)
        return 2
    except RecursionError:
        print(f"{PROG}: input too deeply nested", file=sys.stderr)
        return 2
    except OSError as exc:
        print(f"{PROG}: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
