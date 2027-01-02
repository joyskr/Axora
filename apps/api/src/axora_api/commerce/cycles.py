"""Exact anchored UTC calendar arithmetic and approved independent proration."""

from calendar import monthrange
from datetime import UTC, datetime
from typing import Literal

Frequency = Literal["MONTHLY", "QUARTERLY", "ANNUAL"]


def anchored_boundary(anchor: datetime, frequency: Frequency, index: int) -> datetime:
    if anchor.tzinfo is None or anchor.utcoffset() is None or type(index) is not int or index < 0:
        raise ValueError("Aware anchor and nonnegative cycle index required")
    months = {"MONTHLY": 1, "QUARTERLY": 3, "ANNUAL": 12}[frequency]
    utc = anchor.astimezone(UTC)
    month_index = utc.year * 12 + utc.month - 1 + months * index
    year, month0 = divmod(month_index, 12)
    month = month0 + 1
    return utc.replace(year=year, month=month, day=min(utc.day, monthrange(year, month)[1]))


def _microseconds(start: datetime, end: datetime) -> int:
    if any(t.tzinfo is None or t.utcoffset() is None for t in (start, end)):
        raise ValueError("Aware timestamp required")
    delta = end.astimezone(UTC) - start.astimezone(UTC)
    return (delta.days * 86400 + delta.seconds) * 1000000 + delta.microseconds


def prorate_difference(
    old: int, new: int, start: datetime, end: datetime, effective: datetime, *, money: bool
) -> int:
    """Money half-up; credit units floor. Nonpositive difference has no grant."""
    if any(type(n) is not int or not 0 <= n <= 2**63 - 1 for n in (old, new)):
        raise ValueError("Invalid integer amounts")
    total = _microseconds(start, end)
    remaining = _microseconds(effective, end)
    if total <= 0 or not 0 <= remaining <= total:
        raise ValueError("Effective time outside cycle")
    numerator = max(0, new - old) * remaining
    return (2 * numerator + total) // (2 * total) if money else numerator // total
