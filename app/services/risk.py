from __future__ import annotations

from dataclasses import dataclass

from app.config import AppConfig, load_config
from app.schemas import BBox, RiskLevel


@dataclass(frozen=True)
class RiskAssessment:
    area_ratio: float
    risk_score: int
    risk_level: RiskLevel


class RiskScorer:
    def __init__(self, config: AppConfig | None = None) -> None:
        self.config = config or load_config()
        self.risk_config = self.config.risk

        total_weight = (
            self.risk_config.area_weight
            + self.risk_config.confidence_weight
        )
        if total_weight != 100:
            raise ValueError("Risk score weights must add up to 100")

    def score_detection(
        self,
        confidence: float,
        bbox: BBox,
    ) -> RiskAssessment:
        if not 0 <= confidence <= 1:
            raise ValueError("confidence must be between 0 and 1")

        area_ratio = bbox.area_ratio
        area_factor = min(
            area_ratio / self.risk_config.area_reference,
            1.0,
        )

        raw_score = (
            self.risk_config.area_weight * area_factor
            + self.risk_config.confidence_weight * confidence
        )
        risk_score = round(max(0.0, min(raw_score, 100.0)))
        risk_level = self.score_to_level(risk_score)

        return RiskAssessment(
            area_ratio=area_ratio,
            risk_score=risk_score,
            risk_level=risk_level,
        )

    def score_to_level(self, risk_score: int) -> RiskLevel:
        if risk_score <= self.risk_config.low_max:
            return RiskLevel.LOW
        if risk_score <= self.risk_config.medium_max:
            return RiskLevel.MEDIUM
        return RiskLevel.HIGH

    @staticmethod
    def overall_level(levels: list[RiskLevel]) -> RiskLevel:
        if not levels:
            return RiskLevel.NONE

        ranking = {
            RiskLevel.NONE: 0,
            RiskLevel.LOW: 1,
            RiskLevel.MEDIUM: 2,
            RiskLevel.HIGH: 3,
        }
        return max(levels, key=ranking.__getitem__)
