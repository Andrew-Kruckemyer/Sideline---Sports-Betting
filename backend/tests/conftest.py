import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker

from app import main
from app.database import get_db


@pytest.fixture
def environment(tmp_path, monkeypatch):
    monkeypatch.setenv("NFL_DATA_MODE", "demo")
    engine = create_engine(f"sqlite:///{tmp_path / 'test.db'}", connect_args={"check_same_thread": False, "timeout": 30})

    @event.listens_for(engine, "connect")
    def configure(connection, _):
        connection.execute("PRAGMA foreign_keys=ON")
        connection.execute("PRAGMA journal_mode=WAL")

    factory = sessionmaker(bind=engine, expire_on_commit=False)
    monkeypatch.setattr(main, "engine", engine)
    monkeypatch.setattr(main, "SessionLocal", factory)

    def override_db():
        with factory() as db:
            yield db

    main.app.dependency_overrides[get_db] = override_db
    with TestClient(main.app) as client:
        client.get("/api/me")
        yield client, factory
    main.app.dependency_overrides.clear()
    engine.dispose()


@pytest.fixture
def client(environment):
    return environment[0]
