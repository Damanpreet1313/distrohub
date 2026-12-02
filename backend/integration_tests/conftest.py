import os
from collections.abc import Iterator
from uuid import UUID

import pytest
from sqlalchemy import create_engine, make_url, text
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, sessionmaker

from app.infrastructure.database.base import Base
from app.infrastructure.database.session import create_session_factory
from app.repositories.unit_of_work import SqlAlchemyUnitOfWork

TEST_DATABASE_URL_ENV = "DISTROHUB_TEST_DATABASE_URL"


@pytest.fixture(scope="session")
def database_url() -> str:
    raw_url = os.environ.get(TEST_DATABASE_URL_ENV)
    if not raw_url:
        pytest.skip(
            f"{TEST_DATABASE_URL_ENV} is required for PostgreSQL integration tests"
        )

    url = make_url(raw_url)
    if url.database != "distrohub_test":
        pytest.fail(
            f"{TEST_DATABASE_URL_ENV} must target the 'distrohub_test' database; "
            f"configured database is {url.database!r}"
        )

    return raw_url


@pytest.fixture(scope="session")
def engine(database_url: str) -> Iterator[Engine]:
    engine = create_engine(database_url, pool_pre_ping=True)

    try:
        with engine.connect() as connection:
            connection.execute(text("SELECT 1"))
    except Exception as exc:
        engine.dispose()
        pytest.skip(f"PostgreSQL is not available: {exc}")

    Base.metadata.create_all(engine)

    yield engine

    engine.dispose()


@pytest.fixture
def session_factory(engine: Engine) -> sessionmaker[Session]:
    return create_session_factory(engine)


@pytest.fixture
def environment_ids(
    session_factory: sessionmaker[Session],
) -> Iterator[list[UUID]]:
    ids: list[UUID] = []

    yield ids

    if not ids:
        return

    with SqlAlchemyUnitOfWork(session_factory) as unit_of_work:
        repository = unit_of_work.environments
        assert repository is not None
        for environment_id in ids:
            repository.delete(environment_id)
