import time
from uuid import UUID, uuid4

import pytest
from sqlalchemy.orm import Session, sessionmaker

from app.infrastructure.database.models import Environment
from app.repositories.environment import EnvironmentRepository
from app.repositories.unit_of_work import SqlAlchemyUnitOfWork


def build_environment(container_id: str | None = None) -> Environment:
    suffix = uuid4().hex
    return Environment(
        container_id=container_id or f"integration-{suffix}",
        container_name=f"distrohub-{suffix}",
        distribution="ubuntu",
        image_reference="ubuntu:24.04",
        network_name=f"distrohub-{suffix}-net",
        status="running",
    )


def get_repository(unit_of_work: SqlAlchemyUnitOfWork) -> EnvironmentRepository:
    repository = unit_of_work.environments
    assert repository is not None
    return repository


def test_creates_and_retrieves_environment(
    session_factory: sessionmaker[Session],
    environment_ids: list[UUID],
) -> None:
    environment = build_environment()

    with SqlAlchemyUnitOfWork(session_factory) as unit_of_work:
        created = get_repository(unit_of_work).create(environment)
        environment_ids.append(created.id)

        assert isinstance(created.id, UUID)

    with SqlAlchemyUnitOfWork(session_factory) as unit_of_work:
        repository = get_repository(unit_of_work)
        by_id = repository.get_by_id(environment.id)
        by_container_id = repository.get_by_container_id(environment.container_id)

    assert by_id is not None
    assert by_container_id is not None
    assert by_id.id == environment.id
    assert by_container_id.id == environment.id
    assert by_id.container_id == environment.container_id
    assert by_id.container_name == environment.container_name
    assert by_id.distribution == environment.distribution
    assert by_id.image_reference == environment.image_reference
    assert by_id.network_name == environment.network_name
    assert by_id.status == environment.status
    assert by_id.created_at.tzinfo is not None
    assert by_id.created_at.utcoffset() is not None
    assert by_id.updated_at.tzinfo is not None
    assert by_id.updated_at.utcoffset() is not None


def test_updates_environment_status(
    session_factory: sessionmaker[Session],
    environment_ids: list[UUID],
) -> None:
    environment = build_environment()

    with SqlAlchemyUnitOfWork(session_factory) as unit_of_work:
        created = get_repository(unit_of_work).create(environment)
        environment_ids.append(created.id)
        original_updated_at = created.updated_at

    time.sleep(0.01)

    with SqlAlchemyUnitOfWork(session_factory) as unit_of_work:
        updated = get_repository(unit_of_work).update_status(
            environment.id,
            "stopped",
        )

    with SqlAlchemyUnitOfWork(session_factory) as unit_of_work:
        fetched = get_repository(unit_of_work).get_by_id(environment.id)

    assert updated is not None
    assert updated.status == "stopped"
    assert fetched is not None
    assert fetched.status == "stopped"
    assert fetched.updated_at > original_updated_at
    assert fetched.updated_at.tzinfo is not None
    assert fetched.updated_at.utcoffset() is not None


def test_deletes_environment(
    session_factory: sessionmaker[Session],
    environment_ids: list[UUID],
) -> None:
    environment = build_environment()

    with SqlAlchemyUnitOfWork(session_factory) as unit_of_work:
        created = get_repository(unit_of_work).create(environment)
        environment_ids.append(created.id)

    with SqlAlchemyUnitOfWork(session_factory) as unit_of_work:
        deleted = get_repository(unit_of_work).delete(environment.id)

    with SqlAlchemyUnitOfWork(session_factory) as unit_of_work:
        fetched = get_repository(unit_of_work).get_by_id(environment.id)

    assert deleted is True
    assert fetched is None


def test_unit_of_work_commits_transaction(
    session_factory: sessionmaker[Session],
    environment_ids: list[UUID],
) -> None:
    environment = build_environment()

    with SqlAlchemyUnitOfWork(session_factory) as unit_of_work:
        created = get_repository(unit_of_work).create(environment)
        environment_ids.append(created.id)

    with SqlAlchemyUnitOfWork(session_factory) as unit_of_work:
        committed = get_repository(unit_of_work).get_by_id(environment.id)

    assert committed is not None
    assert committed.id == environment.id


def test_unit_of_work_rolls_back_transaction(
    session_factory: sessionmaker[Session],
) -> None:
    environment = build_environment()

    with pytest.raises(RuntimeError, match="force rollback"):
        with SqlAlchemyUnitOfWork(session_factory) as unit_of_work:
            created = get_repository(unit_of_work).create(environment)
            rolled_back_id = created.id
            raise RuntimeError("force rollback")

    with SqlAlchemyUnitOfWork(session_factory) as unit_of_work:
        fetched = get_repository(unit_of_work).get_by_id(rolled_back_id)

    assert fetched is None


def test_timestamps_are_timezone_aware(
    session_factory: sessionmaker[Session],
    environment_ids: list[UUID],
) -> None:
    environment = build_environment()

    with SqlAlchemyUnitOfWork(session_factory) as unit_of_work:
        created = get_repository(unit_of_work).create(environment)
        environment_ids.append(created.id)

    with SqlAlchemyUnitOfWork(session_factory) as unit_of_work:
        fetched = get_repository(unit_of_work).get_by_id(environment.id)

    assert fetched is not None
    assert fetched.created_at.tzinfo is not None
    assert fetched.updated_at.tzinfo is not None
    assert fetched.created_at.utcoffset() is not None
    assert fetched.updated_at.utcoffset() is not None
