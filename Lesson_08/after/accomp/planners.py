"""Planners: anything that turns a Request into a plan dict.

Phase 1 has the rule. Phase 2 will add an LLM planner with the SAME
signature, so rendering, validation and evaluation never change.
"""

from .harmony import choose


def rule_planner(request, piano="block", cello="root", overrides=None):
    """One chord per bar by tick coverage; one fixed texture everywhere.

    overrides lets you make a controlled edit, e.g. {2: {"piano": "broken"}}.
    """
    if overrides is None:
        overrides = {}

    bars = []
    for bar in range(1, request.n_bars + 1):
        chord = choose(request.notes_in_bar(bar))
        row = {"bar": bar, "chord": chord, "piano": piano, "cello": cello}
        if bar in overrides:
            row.update(overrides[bar])
        bars.append(row)
    return {"bars": bars}
