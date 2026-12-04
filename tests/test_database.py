from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session

from app.db_models import Base, Detection, Inspection


def test_inspection_and_detection_roundtrip() -> None:
    engine = create_engine("sqlite+pysqlite:///:memory:")
    Base.metadata.create_all(engine)

    with Session(engine) as session:
        inspection = Inspection(
            id="insp_001",
            original_filename="night.jpg",
            stored_filename="insp_001.jpg",
            annotated_filename="insp_001_annotated.jpg",
            image_width=960,
            image_height=540,
            weather_condition="night",
            pothole_count=1,
            risk_level="medium",
            review_status="pending",
            model_name="mock",
            model_version="0.1.0",
        )

        inspection.detections.append(
            Detection(
                id="det_001",
                class_name="pothole",
                confidence=0.87,
                x1=0.2,
                y1=0.5,
                x2=0.45,
                y2=0.8,
                area_ratio=0.075,
                risk_score=69,
                risk_level="medium",
            )
        )

        session.add(inspection)
        session.commit()

        loaded = session.scalar(
            select(Inspection).where(Inspection.id == "insp_001")
        )

        assert loaded is not None
        assert loaded.pothole_count == 1
        assert len(loaded.detections) == 1
        assert loaded.detections[0].class_name == "pothole"
