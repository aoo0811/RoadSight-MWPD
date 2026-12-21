from collections.abc import Generator
from pathlib import Path

from sqlalchemy import create_engine, event, inspect, text
from sqlalchemy.orm import Session, sessionmaker

from app.config import ensure_project_directories, load_config, resolve_project_path
from app.db_models import Base

config = load_config()
ensure_project_directories(config)


def build_database_url() -> str:
    url = config.database.url
    prefix = "sqlite:///"

    if not url.startswith(prefix):
        return url

    database_path = Path(url.removeprefix(prefix))
    database_path = resolve_project_path(database_path)
    database_path.parent.mkdir(parents=True, exist_ok=True)
    return f"sqlite:///{database_path.as_posix()}"


DATABASE_URL = build_database_url()

engine = create_engine(
    DATABASE_URL,
    connect_args={"check_same_thread": False}
    if DATABASE_URL.startswith("sqlite")
    else {},
)


@event.listens_for(engine, "connect")
def enable_sqlite_foreign_keys(dbapi_connection, _connection_record) -> None:
    if DATABASE_URL.startswith("sqlite"):
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()


SessionLocal = sessionmaker(
    bind=engine,
    autoflush=False,
    expire_on_commit=False,
)


def init_db() -> None:
    Base.metadata.create_all(bind=engine)
    if engine.dialect.name != "sqlite":
        return

    existing_columns = {
        column["name"]
        for column in inspect(engine).get_columns("inspections")
    }
    migrations = {
        "road_name": (
            "ALTER TABLE inspections "
            "ADD COLUMN road_name VARCHAR(120)"
        ),
        "media_type": (
            "ALTER TABLE inspections "
            "ADD COLUMN media_type VARCHAR(20) NOT NULL DEFAULT 'image'"
        ),
        "sampled_frames": (
            "ALTER TABLE inspections "
            "ADD COLUMN sampled_frames INTEGER NOT NULL DEFAULT 1"
        ),
        "positive_frames": (
            "ALTER TABLE inspections "
            "ADD COLUMN positive_frames INTEGER NOT NULL DEFAULT 0"
        ),
        "representative_timestamp_sec": (
            "ALTER TABLE inspections "
            "ADD COLUMN representative_timestamp_sec FLOAT NOT NULL DEFAULT 0"
        ),
        "model_pothole_count": (
            "ALTER TABLE inspections "
            "ADD COLUMN model_pothole_count INTEGER NOT NULL DEFAULT 0"
        ),
        "frames_json": (
            "ALTER TABLE inspections "
            "ADD COLUMN frames_json TEXT"
        ),
    }
    with engine.begin() as connection:
        for column_name, sql in migrations.items():
            if column_name not in existing_columns:
                connection.execute(text(sql))
        if "model_pothole_count" not in existing_columns:
            connection.execute(
                text(
                    "UPDATE inspections "
                    "SET model_pothole_count = pothole_count"
                )
            )

    detection_columns = {
        column["name"]
        for column in inspect(engine).get_columns("detections")
    }
    if "source" not in detection_columns:
        with engine.begin() as connection:
            connection.execute(
                text(
                    "ALTER TABLE detections "
                    "ADD COLUMN source VARCHAR(20) NOT NULL DEFAULT 'model'"
                )
            )


def get_db() -> Generator[Session, None, None]:
    with SessionLocal() as session:
        yield session
