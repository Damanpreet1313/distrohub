from collections.abc import Callable
from unittest.mock import Mock
from uuid import UUID, uuid4

import pytest

from app.infrastructure.database.models import Environment
from app.infrastructure.docker.adapter import DockerAdapter
from app.infrastructure.docker.errors import (
    DockerContainerRestartError,
    DockerContainerStartError,
    DockerContainerStatusError,
    DockerContainerStopError,
)
from app.repositories.environment import EnvironmentRepository
from app.services.lifecycle import (
    ContainerRestartError,
    ContainerStartError,
    ContainerStatusError,
    ContainerStopError,
    EnvironmentNotFoundError,
    EnvironmentPersistenceError,
)
from app.services.lifecycle.service import ContainerLifecycleService

CONTAINER_ID = "container-id"


class FakeEnvironmentRepository:
    def __init__(self, environments: list[Environment]) -> None:
        self.environments = {
            environment.container_id: environment for environment in environments
        }

    def get_by_container_id(self, container_id: str) -> Environment | None:
        return self.environments.get(container_id)

    def update_status(self, environment_id: UUID, status: str) -> Environment | None:
        for environment in self.environments.values():
            if environment.id == environment_id:
                environment.status = status
                return environment
        return None


class FakeUnitOfWork:
    def __init__(self, repository: object) -> None:
        self.environments = repository
        self.committed = False
        self.rolled_back = False
        self.closed = False

    def __enter__(self) -> "FakeUnitOfWork":
        return self

    def __exit__(self, exc_type: object, exc_value: object, traceback: object) -> bool:
        if exc_type is None:
            self.committed = True
        else:
            self.rolled_back = True
        self.closed = True
        return False


def build_environment(
    container_id: str = CONTAINER_ID,
    status: str = "running",
) -> Environment:
    return Environment(
        id=uuid4(),
        container_id=container_id,
        container_name=f"{container_id}-name",
        distribution="ubuntu",
        image_reference="ubuntu:24.04",
        network_name=f"{container_id}-net",
        status=status,
    )


def build_service(
    environments: list[Environment] | None = None,
    repository: object | None = None,
    unit_of_work_factory: Callable[[], FakeUnitOfWork] | None = None,
) -> tuple[ContainerLifecycleService, Mock, object, list[FakeUnitOfWork]]:
    docker = Mock(spec=DockerAdapter)
    resolved_repository = (
        repository
        if repository is not None
        else FakeEnvironmentRepository(
            environments if environments is not None else [build_environment()]
        )
    )
    unit_of_works: list[FakeUnitOfWork] = []

    def default_factory() -> FakeUnitOfWork:
        unit_of_work = FakeUnitOfWork(resolved_repository)
        unit_of_works.append(unit_of_work)
        return unit_of_work

    service = ContainerLifecycleService(
        docker,
        unit_of_work_factory or default_factory,
    )
    return service, docker, resolved_repository, unit_of_works


@pytest.mark.parametrize(
    (
        "service_method",
        "docker_method",
        "initial_status",
        "final_status",
    ),
    [
        ("start_container", "start_container", "created", "running"),
        ("stop_container", "stop_container", "running", "exited"),
        ("restart_container", "restart_container", "exited", "running"),
    ],
)
def test_lifecycle_operation_persists_docker_status(
    service_method: str,
    docker_method: str,
    initial_status: str,
    final_status: str,
) -> None:
    environment = build_environment(status=initial_status)
    service, docker, _, unit_of_works = build_service([environment])
    docker.get_container_status.return_value = final_status

    getattr(service, service_method)(CONTAINER_ID)

    getattr(docker, docker_method).assert_called_once_with(CONTAINER_ID)
    docker.get_container_status.assert_called_once_with(CONTAINER_ID)
    assert environment.status == final_status
    assert len(unit_of_works) == 2
    assert unit_of_works[0] is not unit_of_works[1]
    assert all(unit_of_work.committed for unit_of_work in unit_of_works)
    assert all(unit_of_work.closed for unit_of_work in unit_of_works)


def test_lookup_unit_of_work_closes_before_docker_is_called() -> None:
    environment = build_environment()
    service, docker, _, unit_of_works = build_service([environment])
    lookup_closed_during_docker_call: list[bool] = []

    def start_container(container_id: str) -> None:
        lookup_closed_during_docker_call.append(unit_of_works[0].closed)

    docker.start_container.side_effect = start_container
    docker.get_container_status.return_value = "running"

    service.start_container(CONTAINER_ID)

    assert lookup_closed_during_docker_call == [True]
    assert len(unit_of_works) == 2
    assert unit_of_works[0] is not unit_of_works[1]


def test_status_update_uses_separate_unit_of_work() -> None:
    environment = build_environment(status="created")
    service, docker, _, unit_of_works = build_service([environment])
    docker.get_container_status.return_value = "running"

    service.start_container(CONTAINER_ID)

    assert len(unit_of_works) == 2
    assert unit_of_works[0] is not unit_of_works[1]
    assert unit_of_works[0].committed is True
    assert unit_of_works[1].committed is True
    assert environment.status == "running"


@pytest.mark.parametrize(
    "service_method",
    ["start_container", "stop_container", "restart_container"],
)
def test_unknown_environment_causes_no_docker_calls(service_method: str) -> None:
    service, docker, _, unit_of_works = build_service(environments=[])

    with pytest.raises(EnvironmentNotFoundError):
        getattr(service, service_method)("missing-container")

    docker.start_container.assert_not_called()
    docker.stop_container.assert_not_called()
    docker.restart_container.assert_not_called()
    docker.get_container_status.assert_not_called()
    assert unit_of_works[0].rolled_back is True
    assert unit_of_works[0].closed is True


@pytest.mark.parametrize(
    (
        "service_method",
        "docker_method",
        "docker_error",
        "service_error",
        "message",
    ),
    [
        (
            "start_container",
            "start_container",
            DockerContainerStartError,
            ContainerStartError,
            "Unable to start container",
        ),
        (
            "stop_container",
            "stop_container",
            DockerContainerStopError,
            ContainerStopError,
            "Unable to stop container",
        ),
        (
            "restart_container",
            "restart_container",
            DockerContainerRestartError,
            ContainerRestartError,
            "Unable to restart container",
        ),
    ],
)
def test_docker_operation_failure_does_not_update_database(
    service_method: str,
    docker_method: str,
    docker_error: type[Exception],
    service_error: type[Exception],
    message: str,
) -> None:
    environment = build_environment()
    repository = Mock(spec=EnvironmentRepository)
    repository.get_by_container_id.return_value = environment
    service, docker, _, unit_of_works = build_service(repository=repository)
    getattr(docker, docker_method).side_effect = docker_error(
        "internal daemon details"
    )

    with pytest.raises(service_error) as exc_info:
        getattr(service, service_method)(CONTAINER_ID)

    assert str(exc_info.value) == message
    assert "internal" not in str(exc_info.value)
    assert isinstance(exc_info.value.__cause__, docker_error)
    repository.update_status.assert_not_called()
    docker.get_container_status.assert_not_called()
    assert len(unit_of_works) == 1
    assert unit_of_works[0].committed is True
    assert unit_of_works[0].closed is True


def test_docker_status_failure_after_operation_is_mapped_without_persisting() -> None:
    environment = build_environment(status="running")
    service, docker, _, unit_of_works = build_service([environment])
    docker.get_container_status.side_effect = DockerContainerStatusError(
        "internal daemon details"
    )

    with pytest.raises(ContainerStatusError) as exc_info:
        service.start_container(CONTAINER_ID)

    assert str(exc_info.value) == "Unable to retrieve container status"
    assert "internal" not in str(exc_info.value)
    assert isinstance(exc_info.value.__cause__, DockerContainerStatusError)
    assert environment.status == "running"
    assert len(unit_of_works) == 1
    assert unit_of_works[0].committed is True
    assert unit_of_works[0].closed is True


def test_database_update_failure_produces_controlled_error() -> None:
    environment = build_environment()
    repository = Mock(spec=EnvironmentRepository)
    repository.get_by_container_id.return_value = environment
    database_error = RuntimeError("internal database update details")
    repository.update_status.side_effect = database_error
    service, docker, _, unit_of_works = build_service(repository=repository)
    docker.get_container_status.return_value = "running"

    with pytest.raises(EnvironmentPersistenceError) as exc_info:
        service.start_container(CONTAINER_ID)

    assert str(exc_info.value) == "Unable to persist environment"
    assert "internal database update details" not in str(exc_info.value)
    assert exc_info.value.__cause__ is database_error
    assert len(unit_of_works) == 2
    assert unit_of_works[0].committed is True
    assert unit_of_works[1].rolled_back is True
    assert unit_of_works[1].closed is True
    docker.start_container.assert_called_once_with(CONTAINER_ID)
    docker.cleanup_container.assert_not_called()
    docker.cleanup_network.assert_not_called()


def test_database_commit_failure_produces_controlled_error() -> None:
    environment = build_environment()
    repository = FakeEnvironmentRepository([environment])
    database_error = RuntimeError("internal database commit details")

    class CommitFailingUnitOfWork(FakeUnitOfWork):
        def __exit__(
            self,
            exc_type: object,
            exc_value: object,
            traceback: object,
        ) -> bool:
            raise database_error

    lookup_unit_of_work = FakeUnitOfWork(repository)
    failing_unit_of_work = CommitFailingUnitOfWork(repository)
    unit_of_works = iter([lookup_unit_of_work, failing_unit_of_work])
    service, docker, _, _ = build_service(
        repository=repository,
        unit_of_work_factory=lambda: next(unit_of_works),
    )
    docker.get_container_status.return_value = "running"

    with pytest.raises(EnvironmentPersistenceError) as exc_info:
        service.start_container(CONTAINER_ID)

    assert str(exc_info.value) == "Unable to persist environment"
    assert "internal database commit details" not in str(exc_info.value)
    assert exc_info.value.__cause__ is database_error
    assert lookup_unit_of_work.committed is True
    assert lookup_unit_of_work.closed is True
    docker.start_container.assert_called_once_with(CONTAINER_ID)
    docker.cleanup_container.assert_not_called()
    docker.cleanup_network.assert_not_called()


def test_missing_record_during_status_update_produces_controlled_error() -> None:
    environment = build_environment()
    repository = Mock(spec=EnvironmentRepository)
    repository.get_by_container_id.return_value = environment
    repository.update_status.return_value = None
    service, docker, _, unit_of_works = build_service(repository=repository)
    docker.get_container_status.return_value = "running"

    with pytest.raises(EnvironmentPersistenceError) as exc_info:
        service.start_container(CONTAINER_ID)

    assert str(exc_info.value) == "Unable to persist environment"
    assert exc_info.value.__cause__ is None
    assert len(unit_of_works) == 2
    assert unit_of_works[0].committed is True
    assert unit_of_works[1].rolled_back is True
    assert unit_of_works[1].closed is True
    docker.start_container.assert_called_once_with(CONTAINER_ID)
    docker.cleanup_container.assert_not_called()
    docker.cleanup_network.assert_not_called()


def test_uses_fresh_unit_of_work_for_each_lifecycle_operation() -> None:
    environment = build_environment()
    service, docker, _, unit_of_works = build_service([environment])
    docker.get_container_status.return_value = "running"

    service.start_container(CONTAINER_ID)
    service.stop_container(CONTAINER_ID)
    service.restart_container(CONTAINER_ID)

    assert len(unit_of_works) == 6
    assert len({id(unit_of_work) for unit_of_work in unit_of_works}) == 6
    assert all(unit_of_work.committed for unit_of_work in unit_of_works)
    assert all(unit_of_work.closed for unit_of_work in unit_of_works)


def test_returns_container_status_without_database_record() -> None:
    service, docker, _, unit_of_works = build_service(environments=[])
    docker.get_container_status.return_value = "running"

    status = service.get_container_status(CONTAINER_ID)

    assert status == "running"
    assert isinstance(status, str)
    docker.get_container_status.assert_called_once_with(CONTAINER_ID)
    assert unit_of_works == []


def test_maps_direct_status_failure_to_controlled_error() -> None:
    service, docker, _, unit_of_works = build_service(environments=[])
    docker.get_container_status.side_effect = DockerContainerStatusError(
        "internal daemon details"
    )

    with pytest.raises(ContainerStatusError) as exc_info:
        service.get_container_status(CONTAINER_ID)

    assert str(exc_info.value) == "Unable to retrieve container status"
    assert "internal" not in str(exc_info.value)
    assert isinstance(exc_info.value.__cause__, DockerContainerStatusError)
    assert unit_of_works == []
