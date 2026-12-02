from collections.abc import Iterator
from uuid import uuid4

import pytest
from sqlalchemy import create_engine
from sqlalchemy.dialects.postgresql import UUID as PostgreSQLUUID
from sqlalchemy.ext.compiler import compiles
from sqlalchemy.orm import Session

from app.infrastructure.database.base import Base
from app.infrastructure.database.models import Environment
from app.repositories.environment import EnvironmentRepository


@compiles(PostgreSQLUUID, "sqlite")
def compile_postgresql_uuid_for_sqlite(
    type_: PostgreSQLUUID,
    compiler: object,
    **kwargs: object,
) -> str:
    return "CHAR(32)"


@pytest.fixture
def session() -> Iterator[Session]:
    engine = create_engine("sqlite+pysqlite:///:memory:")
    Base.metadata.create_all(engine)

    with Session(engine) as session:
        yield session

    engine.dispose()


def build_environment(container_id: str = "container-1") -> Environment:
    return Environment(
        container_id=container_id,
        container_name=f"distrohub-{container_id}",
        distribution="ubuntu",
        image_reference="ubuntu:24.04",
        network_name=f"distrohub-{container_id}-net",
        status="running",
    )


def test_create_persists_environment_and_assigns_id(session: Session) -> None:
    repository = EnvironmentRepository(session)
    environment = build_environment()

    created = repository.create(environment)

    assert created is environment
    assert created.id is not None
    assert repository.get_by_id(created.id) is environment


def test_create_leaves_commit_to_caller(session: Session) -> None:
    repository = EnvironmentRepository(session)
    environment = repository.create(build_environment())

    session.rollback()

    assert repository.get_by_id(environment.id) is None


def test_get_by_id_returns_none_when_missing(session: Session) -> None:
    repository = EnvironmentRepository(session)

    assert repository.get_by_id(uuid4()) is None


def test_get_by_container_id_returns_matching_environment(session: Session) -> None:
    repository = EnvironmentRepository(session)
    environment = repository.create(build_environment("container-1"))
    repository.create(build_environment("container-2"))

    assert repository.get_by_container_id("container-1") is environment
    assert repository.get_by_container_id("missing") is None


def test_list_all_returns_all_environments(session: Session) -> None:
    repository = EnvironmentRepository(session)
    first = repository.create(build_environment("container-1"))
    second = repository.create(build_environment("container-2"))

    assert set(repository.list_all()) == {first, second}


def test_update_status_updates_existing_environment(session: Session) -> None:
    repository = EnvironmentRepository(session)
    environment = repository.create(build_environment())

    updated = repository.update_status(environment.id, "stopped")

    assert updated is environment
    assert updated.status == "stopped"


def test_update_status_returns_none_when_missing(session: Session) -> None:
    repository = EnvironmentRepository(session)

    assert repository.update_status(uuid4(), "stopped") is None


def test_delete_removes_existing_environment(session: Session) -> None:
    repository = EnvironmentRepository(session)
    environment = repository.create(build_environment())

    assert repository.delete(environment.id) is True
    assert repository.get_by_id(environment.id) is None


def test_delete_returns_false_when_missing(session: Session) -> None:
    repository = EnvironmentRepository(session)

    assert repository.delete(uuid4()) is False
