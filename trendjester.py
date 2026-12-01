#!/usr/bin/env python3
"""trendjester - the Trend Jester engine.

Evergreen comedy tooling for AI agents:

  compile    Turn raw trend "sightings" (JSONL gathered with the agent's own
             web-search tools) into a validated, deduplicated,
             freshness-scored trend pack.
  guard      Check joke text against the dark-mode safety backstop:
             hard bans, review-tier phrases, hidden-character tricks.
  expiry     Report whether a cached trend pack is still fresh enough to
             joke from (fresh / aging / stale).
  selfcheck  Run engine invariants (used by CI).

Design rules:

  - Zero dependencies. Python 3.10+.
  - The engine NEVER touches the network. The agent gathers trends with
    its own search tools and hands them over as data; this engine only
    validates, scores and checks.
  - Fail safe: unusable input, unreadable pattern files or ambiguous
    verdicts are errors, never silent passes.

Exit codes (documented, scriptable):

  0   success (compile ok / guard pass / pack fresh or aging)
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
import os
import re
import sys
import tempfile
import unicodedata
from urllib.parse import urlsplit

# --------------------------------------------------------------------------
# Constants and policy
# --------------------------------------------------------------------------

PROG = "trendjester"
PACK_SCHEMA = "trend-jester/pack@1"
PATTERNS_SCHEMA = "trend-jester/guard-patterns@1"

KINDS = ("sound", "format", "phrase", "character", "hashtag", "event")
PLATFORMS = ("tiktok", "instagram", "youtube", "x", "reddit", "generic")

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

GUARD_MAX_TEXT = 20000              # joke text length cap (chars)
MAX_PATTERN_FILE_BYTES = 256 * 1024  # guard pattern file cap
MAX_RULES_PER_TIER = 500             # guard pattern count cap
MAX_PACK_FILE_BYTES = 2 * 1024 * 1024  # trend pack file cap (2 MiB)

DEFAULT_PATTERNS_FILE = "guard_patterns.json"


# --------------------------------------------------------------------------
# Small utilities
# --------------------------------------------------------------------------

def _is_control(ch: str) -> bool:
    """True for characters that must never survive into pack output or a
    shipped joke: C0/C1 controls (except tab/newline/CR), the Unicode
    Cf (format) category - zero-widths, bidi overrides, soft hyphen,
    word joiner, Arabic letter mark - and the invisible variation
    selectors. Bidi overrides are the 'trojan source' trick; the rest
    are the classic filter-evasion tricks (k<U+2060>ys). Category-based
    so future Cf additions are covered automatically. Memes deserve
    better pranks."""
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
    """Parse an ISO 8601 date or datetime. Naive values are treated as UTC.
    Raises ValueError on anything else."""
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


def warn(stream, lineno: int, reason: str, state: dict) -> None:
    """Print a per-line skip warning, capped so hostile input cannot
    flood the terminal (resource-exhaustion hygiene)."""
    state["count"] += 1
    if state["count"] <= WARN_CAP:
        stream.write(f"{PROG}: line {lineno}: skipped ({reason})\n")
        if state["count"] == WARN_CAP:
            stream.write(f"{PROG}: warning cap reached; further skips silent\n")


# --------------------------------------------------------------------------
# compile: sightings JSONL -> trend pack
# --------------------------------------------------------------------------

def validate_sighting(obj, now: _dt.datetime):
    """Validate one decoded JSONL record.

    Returns (entry, None) on success or (None, reason) on failure.
    Every field is bounds-checked and scrubbed; nothing from the wild
    web reaches the pack unvalidated."""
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
                      "(use the evergreen fallback pack instead)")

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
    if os.path.abspath(args.out) == os.path.abspath(args.sightings) and args.out != "-":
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
        print(f"{PROG}: no valid sightings - nothing to joke about yet", file=sys.stderr)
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
        payload = json.dumps(pack, indent=2, ensure_ascii=False) + "\n"
    else:
        payload = json.dumps(pack, ensure_ascii=False) + "\n"

    if args.out == "-":
        sys.stdout.write(payload)
    else:
        out_path = os.path.abspath(args.out)
        if os.path.exists(out_path) and not args.force:
            print(f"{PROG}: output exists (use --force to overwrite): {args.out}",
                  file=sys.stderr)
            return 2
        out_dir = os.path.dirname(out_path) or "."
        fd, tmp_path = tempfile.mkstemp(prefix=".trendjester-", dir=out_dir)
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
# guard: joke text -> verdict
# --------------------------------------------------------------------------

class _ConfigError(Exception):
    pass


# Heuristic detector for catastrophic-backtracking shapes like (a+)+.
# Imperfect by design and biased toward rejection: a false positive only
# asks the pattern author to rewrite; a false negative hangs the guard.
_NESTED_QUANTIFIER = re.compile(r"\([^()]*[+*{][^()]*\)[+*{?]")


def load_patterns(path: str):
    """Load and compile the guard pattern file. Failures raise _ConfigError
    BEFORE any text is judged: an unreadable rulebook must never produce
    a 'pass'. Pattern files are TRUSTED configuration - keep them small,
    reviewed, and local."""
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
            if _NESTED_QUANTIFIER.search(pattern):
                raise _ConfigError(
                    f'{tier}[{i}] rule "{rule_id}": nested-quantifier shape '
                    f"(possible catastrophic backtracking) - rewrite the pattern")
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
        print(f"{PROG}: text exceeds {GUARD_MAX_TEXT} chars - split the bit up",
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

    hidden = find_control_chars(text)
    if hidden:
        cps = ", ".join(f"U+{cp:04X}" for cp in hidden[:8])
        violations.append({
            "tier": "block",
            "rule": "hidden_characters",
            "detail": f"hidden/bidi control characters present ({cps})",
        })

    for tier, rules in (("block", block_rules), ("review", review_rules)):
        for rule_id, pattern in rules:
            match = pattern.search(text)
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
# expiry: is the cached pack still funny?
# --------------------------------------------------------------------------

def cmd_expiry(args) -> int:
    try:
        if os.path.getsize(args.pack) > MAX_PACK_FILE_BYTES:
            print(f"{PROG}: pack file too large (> {MAX_PACK_FILE_BYTES} bytes)",
                  file=sys.stderr)
            return 2
        with open(args.pack, "r", encoding="utf-8-sig") as fh:
            pack = json.load(fh)
    except FileNotFoundError:
        print(f"{PROG}: pack file not found: {args.pack}", file=sys.stderr)
        return 2
    except (json.JSONDecodeError, UnicodeDecodeError):
        print(f"{PROG}: pack file is not valid JSON: {args.pack}", file=sys.stderr)
        return 2
    except OSError:
        print(f"{PROG}: pack file unreadable: {args.pack}", file=sys.stderr)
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
    if scrub("in\u202Enocent\u202C joke") != "innocent joke":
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

    # 4. Synthetic patterns must block/pass as expected (proves the guard
    #    pipeline end-to-end without shipping spicy fixtures).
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
            print(f"{PROG}: selfcheck FAIL - synthetic patterns: {exc}", file=sys.stderr)
            return 1
        text_ok = "a perfectly normal punchline about databases"
        text_bad = "this contains BLOCKMETOKEN quietly"
        if not any(p.search(text_bad) for _, p in block2):
            print(f"{PROG}: selfcheck FAIL - block pattern did not match", file=sys.stderr)
            return 1
        if any(p.search(text_ok) for _, p in block2 + review2):
            print(f"{PROG}: selfcheck FAIL - clean text flagged", file=sys.stderr)
            return 1
        checks += 1

    print(f"{PROG}: selfcheck OK ({checks} invariant groups, "
          f"{len(block_rules)} block / {len(review_rules)} review rules loaded)")
    return 0


# --------------------------------------------------------------------------
# CLI
# --------------------------------------------------------------------------

def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog=PROG,
        description="Trend Jester engine - evergreen comedy tooling. "
                    "Offline, zero dependencies, never touches the network.")
    sub = parser.add_subparsers(dest="command", required=True)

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

    p_guard = sub.add_parser(
        "guard", help="check joke text against the dark-mode safety backstop")
    p_guard.add_argument("text", nargs="?", default=None, help="joke text")
    p_guard.add_argument("--file", default=None, help="read joke text from a file")
    p_guard.add_argument("--stdin", action="store_true", help="read joke text from stdin")
    p_guard.add_argument("--patterns", default=None,
                         help="custom guard pattern file (default: guard_patterns.json)")
    p_guard.set_defaults(func=cmd_guard)

    p_expiry = sub.add_parser(
        "expiry", help="check whether a cached trend pack is fresh, aging or stale")
    p_expiry.add_argument("pack", help="path to a trend pack JSON file")
    p_expiry.add_argument("--now", default=None,
                          help="pin 'now' (ISO 8601) for reproducible checks")
    p_expiry.set_defaults(func=cmd_expiry)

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
    except OSError as exc:
        print(f"{PROG}: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
