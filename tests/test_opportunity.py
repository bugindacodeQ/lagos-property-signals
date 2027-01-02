from pathlib import Path

import pytest

from property_signals.features.listings import listing_signals
from property_signals.scoring.opportunity import score_listing
from property_signals.storage import connect


def test_opportunity_requires_comparable_inventory():
    signal = {"status": "active", "comparable_count": 4,
              "below_comparable_median_pct": 18.0, "price_change_count": 1,
              "days_observed": 40}
    result = score_listing(signal)
    assert result["opportunity_score"] is None
    assert result["score_confidence"] == "insufficient_peers"


def test_opportunity_score_explains_asking_price_signal():
    signal = {"status": "active", "comparable_count": 12,
              "below_comparable_median_pct": 15.0, "price_change_count": 1,
              "days_observed": 45}
    result = score_listing(signal)
    assert result["opportunity_score"] == 70
    assert result["score_confidence"] == "moderate"
    assert "below peer asking median" in result["score_reasons"]


def test_stale_active_listing_is_not_scored():
    signal = {"status": "active", "is_stale": True, "comparable_count": 10,
              "below_comparable_median_pct": 20.0, "price_change_count": 0,
              "days_observed": 60}
    result = score_listing(signal)
    assert result["opportunity_score"] is None
    assert result["score_confidence"] == "stale"


def test_listing_as_of_requires_timezone():
    with connect(Path(":memory:")) as connection:
        with pytest.raises(ValueError, match="timezone"):
            listing_signals(connection, "agency", "2026-12-31T10:00:00")
