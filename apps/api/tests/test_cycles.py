from datetime import UTC, datetime, timedelta, timezone

import pytest

from axora_api.commerce.cycles import anchored_boundary, prorate_difference


def test_anchor_clamping_and_restoration():
    anchor = datetime(2024, 1, 31, 10, 12, 13, tzinfo=UTC)
    assert anchored_boundary(anchor, "MONTHLY", 1) == datetime(2024, 2, 29, 10, 12, 13, tzinfo=UTC)
    assert anchored_boundary(anchor, "MONTHLY", 2) == datetime(2024, 3, 31, 10, 12, 13, tzinfo=UTC)
    assert anchored_boundary(anchor, "QUARTERLY", 1) == datetime(
        2024, 4, 30, 10, 12, 13, tzinfo=UTC
    )
    assert anchored_boundary(anchor, "ANNUAL", 1) == datetime(2025, 1, 31, 10, 12, 13, tzinfo=UTC)
    leap = datetime(2024, 2, 29, tzinfo=UTC)
    assert anchored_boundary(leap, "ANNUAL", 4) == datetime(2028, 2, 29, tzinfo=UTC)
    local = datetime(2025, 1, 1, 1, tzinfo=timezone(timedelta(hours=5, minutes=30)))
    assert anchored_boundary(local, "MONTHLY", 1) == datetime(2025, 1, 31, 19, 30, tzinfo=UTC)
    with pytest.raises(ValueError):
        anchored_boundary(datetime(2025, 1, 1), "MONTHLY", 1)


def test_proration_exact_independent_cycles():
    start = datetime(2025, 1, 1, tzinfo=UTC)
    end = start + timedelta(days=2)
    effective = start + timedelta(days=1)
    assert prorate_difference(100, 103, start, end, effective, money=True) == 2
    assert prorate_difference(100, 103, start, end, effective, money=False) == 1
    assert prorate_difference(100, 103, start, end, end, money=True) == 0
    assert prorate_difference(103, 100, start, end, effective, money=False) == 0
    with pytest.raises(ValueError):
        prorate_difference(0, 10, start, end, end + timedelta(seconds=1), money=False)
