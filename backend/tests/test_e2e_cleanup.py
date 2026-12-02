import warnings
from unittest.mock import Mock
from uuid import UUID, uuid4

import pytest

import e2e_tests.conftest as e2e_conftest
from app.infrastructure.database.models import Environment
from e2e_tests.conftest import ProvisionedResources


class FakeEnvironmentRepository:
    def __init__(self, environment: Environment | None = None) -> None:
        self.environment = environment
        self.deleted_ids: list[UUID] = []
        self.looked_up_container_ids: list[str] = []

    def delete(self, environment_id: UUID) -> bool:
        self.deleted_ids.append(environment_id)
        return True

    def get_by_container_id(self, container_id: str) -> Environment | None:
        self.looked_up_container_ids.append(container_id)
        return self.environment


class FakeUnitOfWork:
    def __init__(self, repository: FakeEnvironmentRepository) -> None:
        self.environments = repository

    def __enter__(self) -> "FakeUnitOfWork":
        return self

    def __exit__(self, exc_type: object, exc_value: object, traceback: object) -> bool:
        return False


def install_fake_unit_of_work(
    monkeypatch: pytest.MonkeyPatch,
    repository: FakeEnvironmentRepository,
) -> None:
    unit_of_work = FakeUnitOfWork(repository)
    monkeypatch.setattr(
        e2e_conftest,
        "SqlAlchemyUnitOfWork",
        lambda _: unit_of_work,
    )


def test_container_cleanup_failure_does_not_prevent_other_cleanup(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    environment_id = uuid4()
    repository = FakeEnvironmentRepository()
    install_fake_unit_of_work(monkeypatch, repository)
    docker = Mock()
    docker.cleanup_container.side_effect = RuntimeError("container cleanup failed")
    resources = ProvisionedResources(
        container_id="container-1",
        network_name="network-1",
        environment_id=environment_id,
    )

    with pytest.warns(pytest.PytestWarning, match="container container-1"):
        resources.cleanup(docker, Mock())

    docker.cleanup_container.assert_called_once_with("container-1")
    docker.cleanup_network.assert_called_once_with("network-1")
    assert repository.deleted_ids == [environment_id]


def test_network_cleanup_failure_does_not_prevent_other_cleanup(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    environment_id = uuid4()
    repository = FakeEnvironmentRepository()
    install_fake_unit_of_work(monkeypatch, repository)
    docker = Mock()
    docker.cleanup_network.side_effect = RuntimeError("network cleanup failed")
    resources = ProvisionedResources(
        container_id="container-1",
        network_name="network-1",
        environment_id=environment_id,
    )

    with pytest.warns(pytest.PytestWarning, match="network network-1"):
        resources.cleanup(docker, Mock())

    docker.cleanup_container.assert_called_once_with("container-1")
    docker.cleanup_network.assert_called_once_with("network-1")
    assert repository.deleted_ids == [environment_id]


def test_database_cleanup_failure_does_not_prevent_docker_cleanup(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    environment_id = uuid4()
    repository = FakeEnvironmentRepository()
    repository.delete = Mock(side_effect=RuntimeError("database cleanup failed"))
    install_fake_unit_of_work(monkeypatch, repository)
    docker = Mock()
    resources = ProvisionedResources(
        container_id="container-1",
        network_name="network-1",
        environment_id=environment_id,
    )

    with pytest.warns(pytest.PytestWarning, match="database record"):
        resources.cleanup(docker, Mock())

    docker.cleanup_container.assert_called_once_with("container-1")
    docker.cleanup_network.assert_called_once_with("network-1")


def test_multiple_cleanup_failures_are_reported_without_raising(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    repository = FakeEnvironmentRepository()
    repository.delete = Mock(side_effect=RuntimeError("database cleanup failed"))
    install_fake_unit_of_work(monkeypatch, repository)
    docker = Mock()
    docker.cleanup_container.side_effect = RuntimeError("container cleanup failed")
    docker.cleanup_network.side_effect = RuntimeError("network cleanup failed")
    resources = ProvisionedResources(
        container_id="container-1",
        network_name="network-1",
        environment_id=uuid4(),
    )

    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        resources.cleanup(docker, Mock())

    assert len(caught) == 3
    assert all(
        issubclass(warning.category, pytest.PytestWarning)
        for warning in caught
    )


def test_cleanup_falls_back_to_container_id_lookup(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    environment = Mock(spec=Environment)
    environment.id = uuid4()
    repository = FakeEnvironmentRepository(environment)
    install_fake_unit_of_work(monkeypatch, repository)
    docker = Mock()
    resources = ProvisionedResources(
        container_id="container-1",
        network_name="network-1",
    )

    resources.cleanup(docker, Mock())

    docker.cleanup_container.assert_called_once_with("container-1")
    docker.cleanup_network.assert_called_once_with("network-1")
    assert repository.looked_up_container_ids == ["container-1"]
    assert repository.deleted_ids == [environment.id]


def test_database_cleanup_does_nothing_without_identifiers(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    repository = FakeEnvironmentRepository()
    install_fake_unit_of_work(monkeypatch, repository)
    docker = Mock()
    resources = ProvisionedResources()

    resources.cleanup(docker, Mock())

    docker.cleanup_container.assert_not_called()
    docker.cleanup_network.assert_not_called()
    assert repository.looked_up_container_ids == []
    assert repository.deleted_ids == []
