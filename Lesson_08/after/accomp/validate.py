"""Plan parsing and validation (Q76, Q78).

Checks run in a fixed order and stop at the FIRST failure, because the
first failure tells you what to fix:

  1. parse        - is it JSON at all? (truncation, missing brace)
  2. shape        - exact fields, correct types (bool is not an int!)
  3. order        - bars 1..N, no gaps, no duplicates
  4. vocabulary   - only chords/patterns the renderer knows
  5. ensemble     - at least one accompaniment part sounds each bar
  6. constraints  - the singer's instructions, tested on EXPANDED notes
  7. ranges       - every rendered pitch inside the chosen registers

The PlanError carries a machine-readable dict, so in Phase 2 the same
error can be sent back to an LLM as a tool result.
"""

import json

from .harmony import ORDER, RANGES
from .patterns import PATTERNS, expand
from .timing import PPQ, bar_start

ROW_FIELDS = {"bar", "chord", "piano", "cello"}


class PlanError(ValueError):
    """A plan failed one of the checks.

    check   - which check failed, e.g. "shape" or "order"
    details - a dict that can be printed as JSON; any extra keyword
              arguments (row=..., bar=...) are added to it
    """

    def __init__(self, check, message, **extra):
        super().__init__("[" + check + "] " + message)
        self.check = check
        self.details = {"ok": False, "check": check, "error": message}
        self.details.update(extra)


# ---------- 1. parse ----------

def reject_duplicates(pairs):
    """Called by json.loads for every JSON object, with its (key, value) pairs.

    json's default would silently keep the LAST value of a repeated key.
    We refuse instead.
    """
    seen = []
    dupes = []
    for key, value in pairs:
        if key in seen and key not in dupes:
            dupes.append(key)
        seen.append(key)
    if len(dupes) > 0:
        raise PlanError("parse", f"duplicate field(s) {sorted(dupes)}")
    return dict(pairs)


def parse(text):
    try:
        return json.loads(text, object_pairs_hook=reject_duplicates)
    except json.JSONDecodeError as e:
        raise PlanError("parse", f"not valid JSON ({e.msg} at char {e.pos})")


# ---------- 2-5. structure ----------

def check_structure(plan, request):
    # 2. shape
    if not isinstance(plan, dict) or set(plan) != {"bars"}:
        raise PlanError("shape", 'top level must be exactly {"bars": [...]}')
    bars = plan["bars"]
    if not isinstance(bars, list):
        raise PlanError("shape", '"bars" must be an array')

    row_number = 1
    for row in bars:
        if not isinstance(row, dict) or set(row) != ROW_FIELDS:
            if isinstance(row, dict):
                got = sorted(row)
            else:
                got = type(row).__name__
            raise PlanError("shape", f"row {row_number} must have exactly {sorted(ROW_FIELDS)}",
                            row=row_number, got=got)
        # type(...) is int, so True/False don't sneak through as 1/0
        if type(row["bar"]) is not int:
            raise PlanError("shape", f"row {row_number}: bar must be an integer",
                            row=row_number, got=repr(row["bar"]))
        for field in ("chord", "piano", "cello"):
            if not isinstance(row[field], str):
                raise PlanError("shape", f"row {row_number}: {field} must be a string",
                                row=row_number, field=field)
        row_number = row_number + 1

    # 3. order
    numbers = []
    for row in bars:
        numbers.append(row["bar"])
    expected = list(range(1, request.n_bars + 1))
    if numbers != expected:
        # find the first row (1-based) where they differ
        bad = min(len(numbers), len(expected)) + 1
        for i in range(min(len(numbers), len(expected))):
            if numbers[i] != expected[i]:
                bad = i + 1
                break
        raise PlanError("order", f"expected bars {expected}, got {numbers}",
                        row=bad, expected=expected, got=numbers)

    # 4. vocabulary
    for row in bars:
        if row["chord"] not in ORDER:
            raise PlanError("vocabulary", f"bar {row['bar']}: unknown chord '{row['chord']}'",
                            bar=row["bar"], field="chord", allowed=list(ORDER))
        for part in PATTERNS:
            table = PATTERNS[part]
            if row[part] not in table:
                raise PlanError("vocabulary",
                                f"bar {row['bar']}: {part} cannot play '{row[part]}'",
                                bar=row["bar"], field=part, allowed=list(table))

    # 5. ensemble
    if not request.ensemble or any(p not in PATTERNS for p in request.ensemble):
        raise ValueError(f"Unsupported ensemble: {request.ensemble}")
    for row in bars:
        for part in PATTERNS:
            if part not in request.ensemble and row[part] != "rest":
                raise PlanError("ensemble", f"bar {row['bar']}: {part} must rest",
                                bar=row["bar"], part=part)
        if row["piano"] == "rest" and row["cello"] == "rest":
            raise PlanError("ensemble", f"bar {row['bar']}: no accompaniment part sounds",
                            bar=row["bar"])


# ---------- 6. constraints ----------

def constraint_window(c, request):
    """Resolve a constraint to a half-open tick interval [left, right).

    Two spellings:
      {"anchor": "n10", "length_ticks": 480}       follows the word if bars shift
      {"bar": 2, "from_beat": 4, "to_beat": 5}     beats are 1-based, to_beat exclusive
    """
    if "anchor" in c:
        left = request.note(c["anchor"]).start
        right = left + c["length_ticks"]
        return left, right

    start = bar_start(c["bar"])
    from_beat = c.get("from_beat", 1)
    to_beat = c.get("to_beat", from_beat + 1)
    left = start + (from_beat - 1) * PPQ
    right = start + (to_beat - 1) * PPQ
    return left, right


def attacks_in(notes, left, right):
    """Attacks inside [left, right). A held note from earlier is fine."""
    attacks = []
    for start, stop, pitch in notes:
        if left <= start < right and start not in attacks:
            attacks.append(start)
    attacks.sort()
    return attacks


def overlaps(start, stop, left, right):
    """True if [start, stop) and [left, right) share any time."""
    return start < right and stop > left


def sounds_during(notes, left, right):
    """Any overlap with [left, right), including notes held from earlier."""
    for start, stop, pitch in notes:
        if overlaps(start, stop, left, right):
            return True
    return False


def check_constraints(parts, request):
    for c in request.constraints:
        part = c["part"]
        rule = c["rule"]
        left, right = constraint_window(c, request)
        notes = parts[part]

        if rule == "no_attack":
            hits = attacks_in(notes, left, right)
            if len(hits) > 0:
                raise PlanError("constraints", f"{part} attacks inside [{left}, {right})",
                                part=part, rule=rule, window=[left, right],
                                observed_attacks=hits)

        elif rule == "silence":
            if sounds_during(notes, left, right):
                starts = []
                for start, stop, pitch in notes:
                    if overlaps(start, stop, left, right) and start not in starts:
                        starts.append(start)
                starts.sort()
                raise PlanError("constraints", f"{part} sounds inside [{left}, {right})",
                                part=part, rule=rule, window=[left, right],
                                observed_attacks=starts)

        elif rule == "sound":
            if not sounds_during(notes, left, right):
                raise PlanError("constraints", f"{part} is silent inside [{left}, {right})",
                                part=part, rule=rule, window=[left, right])

        else:
            # a mistake in the request, not in the plan
            raise ValueError(f"Unknown constraint rule '{rule}'")


# ---------- 7. ranges ----------

def check_ranges(parts):
    for part in parts:
        lo, hi = RANGES[part]
        for start, stop, pitch in parts[part]:
            if pitch < lo or pitch > hi:
                raise PlanError("ranges", f"{part} pitch {pitch} outside {lo}..{hi}",
                                part=part, tick=start, pitch=pitch)


def validate(plan, request):
    """Run every check in order. Returns the expanded parts on success."""
    check_structure(plan, request)
    parts = expand(plan)
    check_constraints(parts, request)
    check_ranges(parts)
    return parts
