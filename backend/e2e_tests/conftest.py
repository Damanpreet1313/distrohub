import os
import warnings
from collections.abc import Iterator
from dataclasses import dataclass
from uuid import UUID

import pytest
from docker.errors import DockerException
from sqlalchemy import create_engine, make_url, text
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, sessionmaker

from app.infrastructure.database.base import Base
from app.infrastructure.database.session import create_session_factory
from app.infrastructure.docker.adapter import DockerAdapter
from app.infrastructure.docker.client import create_docker_client
from app.infrastructure.docker.errors import DockerConnectionError
from app.repositories.unit_of_work import SqlAlchemyUnitOfWork

TEST_DATABASE_URL_ENV = "DISTROHUB_TEST_DATABASE_URL"


@pytest.fixture(scope="session")
def database_url() -> str:
    raw_url = os.environ.get(TEST_DATABASE_URL_ENV)
    if not raw_url:
        pytest.skip(
            f"{TEST_DATABASE_URL_ENV} is required for end-to-end tests"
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


@pytest.fixture(scope="session")
def docker_adapter() -> Iterator[DockerAdapter]:
    adapter: DockerAdapter | None = None

    try:
        adapter = DockerAdapter(create_docker_client())
        adapter.ping()
    except (DockerConnectionError, DockerException, OSError) as exc:
        if adapter is not None:
            adapter.close()
        pytest.skip(f"Docker is not available: {exc}")

    assert adapter is not None

    yield adapter

    adapter.close()


@dataclass
class ProvisionedResources:
    container_id: str | None = None
    network_name: str | None = None
    environment_id: UUID | None = None

    def cleanup(
        self,
        docker_adapter: DockerAdapter,
        session_factory: sessionmaker[Session],
    ) -> None:
        failures: list[tuple[str, Exception]] = []

        if self.container_id is not None:
            try:
                docker_adapter.cleanup_container(self.container_id)
            except Exception as exc:
                failures.append((f"container {self.container_id}", exc))

        if self.network_name is not None:
            try:
                docker_adapter.cleanup_network(self.network_name)
            except Exception as exc:
                failures.append((f"network {self.network_name}", exc))

        if self.environment_id is not None or self.container_id is not None:
            try:
                self._cleanup_database(session_factory)
            except Exception as exc:
                failures.append(("database record", exc))

        for resource, exc in failures:
            warnings.warn(
                f"Failed to clean up E2E {resource}: {exc}",
                pytest.PytestWarning,
                stacklevel=2,
            )

    def _cleanup_database(
        self,
        session_factory: sessionmaker[Session],
    ) -> None:
        with SqlAlchemyUnitOfWork(session_factory) as unit_of_work:
            repository = unit_of_work.environments
            if repository is None:
                return

            if self.environment_id is not None:
                repository.delete(self.environment_id)
            elif self.container_id is not None:
                environment = repository.get_by_container_id(self.container_id)
                if environment is not None:
                    repository.delete(environment.id)


@pytest.fixture
def provisioned_resources(
    docker_adapter: DockerAdapter,
    session_factory: sessionmaker[Session],
) -> Iterator[ProvisionedResources]:
    resources = ProvisionedResources()

    yield resources

    resources.cleanup(docker_adapter, session_factory)
