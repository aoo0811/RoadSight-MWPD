import pytest

from app.schemas import BBox, RiskLevel
from app.services.risk import RiskScorer


@pytest.fixture
def scorer() -> RiskScorer:
    return RiskScorer()


def test_large_high_confidence_box_is_high_risk(
    scorer: RiskScorer,
) -> None:
    bbox = BBox(x1=0.1, y1=0.1, x2=0.7, y2=0.7)

    result = scorer.score_detection(
        confidence=1.0,
        bbox=bbox,
    )

    assert result.area_ratio == pytest.approx(0.36)
    assert result.risk_score == 100
    assert result.risk_level == RiskLevel.HIGH


def test_small_low_confidence_box_is_low_risk(
    scorer: RiskScorer,
) -> None:
    bbox = BBox(x1=0.1, y1=0.1, x2=0.15, y2=0.15)

    result = scorer.score_detection(
        confidence=0.2,
        bbox=bbox,
    )

    assert result.risk_score < 40
    assert result.risk_level == RiskLevel.LOW


def test_invalid_confidence_is_rejected(
    scorer: RiskScorer,
) -> None:
    bbox = BBox(x1=0.1, y1=0.1, x2=0.2, y2=0.2)

    with pytest.raises(ValueError):
        scorer.score_detection(confidence=1.2, bbox=bbox)


def test_overall_level_for_empty_results(
    scorer: RiskScorer,
) -> None:
    assert scorer.overall_level([]) == RiskLevel.NONE


def test_overall_level_uses_highest_level(
    scorer: RiskScorer,
) -> None:
    levels = [
        RiskLevel.LOW,
        RiskLevel.HIGH,
        RiskLevel.MEDIUM,
    ]

    assert scorer.overall_level(levels) == RiskLevel.HIGH
