from pathlib import Path

from alembic.config import Config
from sqlalchemy import create_engine, inspect

from alembic import command
from app.db import Base

SERVICE_DIR = Path(__file__).resolve().parents[2]


def test_migration_matches_the_models(tmp_path, monkeypatch):
    url = f"sqlite:///{tmp_path / 'trading.db'}"
    monkeypatch.setenv("TRADING_DATABASE_URL", url)
    config = Config(str(SERVICE_DIR / "alembic.ini"))
    config.set_main_option("script_location", str(SERVICE_DIR / "alembic"))

    engine = create_engine(url)
    try:
        command.upgrade(config, "head")
        inspector = inspect(engine)
        for table in Base.metadata.sorted_tables:
            migrated = {c["name"] for c in inspector.get_columns(table.name)}
            assert migrated == {c.name for c in table.columns}, table.name

        command.downgrade(config, "base")
        assert set(inspect(engine).get_table_names()) == {"alembic_version"}
    finally:
        engine.dispose()
