from __future__ import annotations

from app.schemas import ReviewStatus, RiskLevel

RISK_LABELS = {
    RiskLevel.NONE: "no detected risk",
    RiskLevel.LOW: "low risk",
    RiskLevel.MEDIUM: "medium risk",
    RiskLevel.HIGH: "high risk",
}


def get_correction_counts(inspection) -> tuple[int, int]:
    manual_added = sum(
        1 for item in inspection.detections if item.source == "manual"
    )
    model_remaining = sum(
        1 for item in inspection.detections if item.source != "manual"
    )
    false_positive_removed = max(
        0,
        int(inspection.model_pothole_count or 0) - model_remaining,
    )
    return manual_added, false_positive_removed


def build_conclusion(
    *,
    road_name: str | None,
    media_type: str,
    pothole_count: int,
    risk_level: str,
    sampled_frames: int,
    positive_frames: int,
    review_status: str,
    model_pothole_count: int,
    manual_added_count: int,
    false_positive_removed_count: int,
) -> str:
    prefix = f"{road_name.strip()}: " if road_name and road_name.strip() else ""
    risk_label = RISK_LABELS.get(RiskLevel(risk_level), risk_level)
    source = (
        f"Video analysis sampled {sampled_frames} frames, with suspected "
        f"potholes in {positive_frames} frames; "
        if media_type == "video"
        else ""
    )

    if review_status == ReviewStatus.REJECTED.value:
        return (
            f"{prefix}Manual review marked this record as a false detection. "
            "It is excluded from the repair candidate list."
        )

    if pothole_count == 0:
        if (
            false_positive_removed_count > 0
            and review_status == ReviewStatus.CORRECTED.value
        ):
            return (
                f"{prefix}{source}Manual review removed "
                f"{false_positive_removed_count} model false positive(s) and "
                "confirmed no potholes. It is excluded from the repair "
                "candidate list."
            )
        if review_status in {
            ReviewStatus.CONFIRMED.value,
            ReviewStatus.CORRECTED.value,
        }:
            return (
                f"{prefix}Manual review confirmed no potholes. It is "
                "excluded from the repair candidate list."
            )
        return f"{prefix}{source}No obvious potholes found; awaiting manual review."

    corrected_detail = ""
    if (
        manual_added_count > 0
        or false_positive_removed_count > 0
    ):
        corrected_detail = (
            f"The model originally detected {model_pothole_count}, "
            f"{manual_added_count} manually added, and "
            f"{false_positive_removed_count} false positive(s) removed; "
        )

    if review_status == ReviewStatus.PENDING.value:
        return (
            f"{prefix}{source}{corrected_detail}{pothole_count} suspected "
            f"pothole(s) currently found, with an overall {risk_label} "
            "alert. Awaiting manual review before inclusion in the repair "
            "candidate list."
        )

    return (
        f"{prefix}{source}{corrected_detail}Manual review confirmed "
        f"{pothole_count} pothole(s), with an overall {risk_label} alert. "
        "Recommended for the repair candidate list."
    )
