"""Combine trial levels into one level per limb.

The SC-ITWp study used the most frequent (modal) level across a limb's trials,
with ties assigned to the more severe level. With an even number of trials,
ties are common and push mild limbs toward more severe levels, so an odd number
of trials (at least three) is recommended.
"""
from __future__ import annotations

from collections import Counter

from .classifier import LEVEL_RANK


def modal_level(levels: list[str]) -> tuple[str | None, bool]:
    """Return (modal level, tie) for a list of trial levels; (None, False) if empty."""
    levels = [lv for lv in levels if lv in LEVEL_RANK]
    if not levels:
        return None, False
    counts = Counter(levels)
    top = max(counts.values())
    tied = [lv for lv, n in counts.items() if n == top]
    return max(tied, key=LEVEL_RANK.get), len(tied) > 1
