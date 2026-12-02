import re
from collections.abc import Callable
from unittest.mock import Mock
from uuid import UUID, uuid4

import pytest

from app.domain.distributions import UnknownDistributionError, get_distribution
from app.infrastructure.database.models import Environment
from app.infrastructure.docker.adapter import DockerAdapter
from app.infrastructure.docker.errors import (
    DockerContainerCreationError,
    DockerContainerStartError,
    DockerImagePullError,
    DockerNetworkError,
)
from app.infrastructure.docker.models import ContainerSecurityConfig
from app.services.provisioning import (
    ContainerCreationError,
    ContainerStartupError,
    EnvironmentPersistenceError,
    ImagePullError,
    ProvisionedContainer,
    ProvisioningService,
)

SUPPORTED_DISTRIBUTIONS = [
    ("ubuntu", "ubuntu:24.04"),
    ("debian", "debian:bookworm-slim"),
    ("alpine", "alpine:3.21"),
]


class FakeEnvironmentRepository:
    def __init__(self) -> None:
        self.environments: list[Environment] = []

    def create(self, environment: Environment) -> Environment:
        environment.id = uuid4()
        self.environments.append(environment)
        return environment


class FakeUnitOfWork:
    def __init__(self, repository: FakeEnvironmentRepository | None = None) -> None:
        self.environments = repository or FakeEnvironmentRepository()

    def __enter__(self) -> "FakeUnitOfWork":
        return self

    def __exit__(self, exc_type: object, exc_value: object, traceback: object) -> bool:
        return False


def build_service(
    docker: Mock,
    unit_of_work_factory: Callable[[], FakeUnitOfWork] | None = None,
) -> ProvisioningService:
    factory = unit_of_work_factory or (lambda: FakeUnitOfWork())
    return ProvisioningService(
        docker,
        factory,
        name_factory=lambda identifier: f"distrohub-{identifier}-fixed",
    )


def build_docker_mock() -> Mock:
    docker = Mock(spec=DockerAdapter)
    docker.create_container.return_value = "container-id"
    return docker


@pytest.mark.parametrize(("identifier", "image_reference"), SUPPORTED_DISTRIBUTIONS)
def test_provisions_supported_distribution(
    identifier: str, image_reference: str
) -> None:
    docker = build_docker_mock()
    repository = FakeEnvironmentRepository()
    service = build_service(docker, lambda: FakeUnitOfWork(repository))

    result = service.provision(identifier)

    name = f"distrohub-{identifier}-fixed"
    network_name = f"{name}-net"

    assert result == ProvisionedContainer(
        container_id="container-id",
        name=name,
        network_name=network_name,
        distribution=get_distribution(identifier),
        environment_id=result.environment_id,
    )
    assert isinstance(result.environment_id, UUID)
    docker.pull_image.assert_called_once_with(image_reference)
    docker.ensure_network.assert_called_once_with(network_name)
    docker.start_container.assert_called_once_with("container-id")

    config = docker.create_container.call_args.args[0]
    assert config.image_reference == image_reference
    assert config.name == name
    assert config.network_name == network_name
    assert config.command == ("tail", "-f", "/dev/null")
    assert config.labels == {
        "distrohub.managed": "true",
        "distrohub.distribution": identifier,
    }

    assert len(repository.environments) == 1
    environment = repository.environments[0]
    assert environment.id == result.environment_id
    assert environment.container_id == "container-id"
    assert environment.container_name == name
    assert environment.distribution == identifier
    assert environment.image_reference == image_reference
    assert environment.network_name == network_name
    assert environment.status == "running"


@pytest.mark.parametrize(
    "identifier",
    ["centos", "fedora", "", "ubuntu:24.04", "nginx:latest"],
)
def test_rejects_unknown_distribution_without_docker_calls(identifier: str) -> None:
    docker = build_docker_mock()
    service = build_service(docker)

    with pytest.raises(UnknownDistributionError):
        service.provision(identifier)

    docker.pull_image.assert_not_called()
    docker.ensure_network.assert_not_called()
    docker.create_container.assert_not_called()
    docker.start_container.assert_not_called()


def test_maps_image_pull_failure_to_controlled_error() -> None:
    docker = build_docker_mock()
    docker.pull_image.side_effect = DockerImagePullError("internal registry details")
    service = build_service(docker)

    with pytest.raises(ImagePullError) as exc_info:
        service.provision("ubuntu")

    assert str(exc_info.value) == "Unable to pull container image"
    assert "internal" not in str(exc_info.value)
    assert isinstance(exc_info.value.__cause__, DockerImagePullError)
    docker.ensure_network.assert_not_called()
    docker.create_container.assert_not_called()
    docker.start_container.assert_not_called()
    docker.cleanup_network.assert_not_called()


def test_maps_docker_creation_failure_to_controlled_error() -> None:
    docker = build_docker_mock()
    docker.create_container.side_effect = DockerContainerCreationError(
        "internal daemon details"
    )
    service = build_service(docker)

    with pytest.raises(ContainerCreationError) as exc_info:
        service.provision("ubuntu")

    assert str(exc_info.value) == "Unable to create container"
    assert "internal" not in str(exc_info.value)
    assert isinstance(exc_info.value.__cause__, DockerContainerCreationError)
    docker.start_container.assert_not_called()
    docker.cleanup_network.assert_called_once_with("distrohub-ubuntu-fixed-net")
    docker.cleanup_container.assert_not_called()


def test_maps_docker_network_failure_to_controlled_error() -> None:
    docker = build_docker_mock()
    docker.ensure_network.side_effect = DockerNetworkError("internal network details")
    service = build_service(docker)

    with pytest.raises(ContainerCreationError) as exc_info:
        service.provision("ubuntu")

    assert str(exc_info.value) == "Unable to prepare isolated container network"
    assert "internal" not in str(exc_info.value)
    assert isinstance(exc_info.value.__cause__, DockerNetworkError)
    docker.create_container.assert_not_called()
    docker.start_container.assert_not_called()


def test_maps_docker_startup_failure_to_controlled_error() -> None:
    docker = build_docker_mock()
    docker.start_container.side_effect = DockerContainerStartError(
        "internal daemon details"
    )
    service = build_service(docker)

    with pytest.raises(ContainerStartupError) as exc_info:
        service.provision("ubuntu")

    assert str(exc_info.value) == "Unable to start container"
    assert "internal" not in str(exc_info.value)
    assert isinstance(exc_info.value.__cause__, DockerContainerStartError)
    docker.cleanup_container.assert_called_once_with("container-id")
    docker.cleanup_network.assert_called_once_with("distrohub-ubuntu-fixed-net")


def test_creation_cleanup_failure_does_not_mask_original_error() -> None:
    docker = build_docker_mock()
    docker.create_container.side_effect = DockerContainerCreationError(
        "original creation failure"
    )
    docker.cleanup_network.side_effect = RuntimeError("cleanup failure")
    service = build_service(docker)

    with pytest.raises(ContainerCreationError) as exc_info:
        service.provision("ubuntu")

    assert str(exc_info.value) == "Unable to create container"
    assert isinstance(exc_info.value.__cause__, DockerContainerCreationError)
    assert str(exc_info.value.__cause__) == "original creation failure"


def test_startup_cleanup_failure_does_not_mask_original_error() -> None:
    docker = build_docker_mock()
    docker.start_container.side_effect = DockerContainerStartError(
        "original startup failure"
    )
    docker.cleanup_container.side_effect = RuntimeError("cleanup failure")
    docker.cleanup_network.side_effect = RuntimeError("cleanup failure")
    service = build_service(docker)

    with pytest.raises(ContainerStartupError) as exc_info:
        service.provision("ubuntu")

    assert str(exc_info.value) == "Unable to start container"
    assert isinstance(exc_info.value.__cause__, DockerContainerStartError)
    assert str(exc_info.value.__cause__) == "original startup failure"


def test_persistence_failure_cleans_up_container_and_network() -> None:
    docker = build_docker_mock()
    persistence_error = RuntimeError("internal database details")
    repository = Mock()
    repository.create.side_effect = persistence_error
    unit_of_work = FakeUnitOfWork()
    unit_of_work.environments = repository
    service = build_service(docker, lambda: unit_of_work)

    with pytest.raises(EnvironmentPersistenceError) as exc_info:
        service.provision("ubuntu")

    assert str(exc_info.value) == "Unable to persist environment"
    assert "internal database details" not in str(exc_info.value)
    assert exc_info.value.__cause__ is persistence_error
    docker.cleanup_container.assert_called_once_with("container-id")
    docker.cleanup_network.assert_called_once_with("distrohub-ubuntu-fixed-net")


def test_persistence_cleanup_failure_does_not_mask_original_error() -> None:
    docker = build_docker_mock()
    persistence_error = RuntimeError("original persistence failure")
    repository = Mock()
    repository.create.side_effect = persistence_error
    unit_of_work = FakeUnitOfWork()
    unit_of_work.environments = repository
    docker.cleanup_container.side_effect = RuntimeError("container cleanup failure")
    docker.cleanup_network.side_effect = RuntimeError("network cleanup failure")
    service = build_service(docker, lambda: unit_of_work)

    with pytest.raises(EnvironmentPersistenceError) as exc_info:
        service.provision("ubuntu")

    assert str(exc_info.value) == "Unable to persist environment"
    assert exc_info.value.__cause__ is persistence_error
    docker.cleanup_container.assert_called_once_with("container-id")
    docker.cleanup_network.assert_called_once_with("distrohub-ubuntu-fixed-net")


def test_commit_failure_cleans_up_and_preserves_original_error() -> None:
    docker = build_docker_mock()
    commit_error = RuntimeError("original commit failure")

    class CommitFailingUnitOfWork(FakeUnitOfWork):
        def __exit__(
            self,
            exc_type: object,
            exc_value: object,
            traceback: object,
        ) -> bool:
            raise commit_error

    service = build_service(docker, CommitFailingUnitOfWork)

    with pytest.raises(EnvironmentPersistenceError) as exc_info:
        service.provision("ubuntu")

    assert exc_info.value.__cause__ is commit_error
    docker.cleanup_container.assert_called_once_with("container-id")
    docker.cleanup_network.assert_called_once_with("distrohub-ubuntu-fixed-net")


def test_uses_fresh_unit_of_work_for_each_provisioning_operation() -> None:
    docker = build_docker_mock()
    first_repository = FakeEnvironmentRepository()
    second_repository = FakeEnvironmentRepository()
    unit_of_works = [
        FakeUnitOfWork(first_repository),
        FakeUnitOfWork(second_repository),
    ]
    unit_of_work_factory = Mock(side_effect=unit_of_works)
    service = build_service(docker, unit_of_work_factory)

    first = service.provision("ubuntu")
    second = service.provision("debian")

    assert unit_of_work_factory.call_count == 2
    assert first_repository.environments[0].id == first.environment_id
    assert second_repository.environments[0].id == second.environment_id


def test_applies_restrictive_container_security_configuration() -> None:
    docker = build_docker_mock()
    service = build_service(docker)

    service.provision("ubuntu")

    security = docker.create_container.call_args.args[0].security

    assert security == ContainerSecurityConfig(
        user="1000:1000",
        privileged=False,
        cap_drop=("ALL",),
        security_opt=("no-new-privileges:true",),
        nano_cpus=500_000_000,
        mem_limit="512m",
        pids_limit=128,
    )


def test_applies_cpu_memory_and_pid_limits() -> None:
    docker = build_docker_mock()
    service = build_service(docker)

    service.provision("alpine")

    security = docker.create_container.call_args.args[0].security

    assert security.nano_cpus == 500_000_000
    assert security.mem_limit == "512m"
    assert security.pids_limit == 128
    assert security.nano_cpus > 0
    assert security.pids_limit > 0


def test_generates_container_name_on_backend() -> None:
    docker = build_docker_mock()
    service = ProvisioningService(docker, lambda: FakeUnitOfWork())

    result = service.provision("debian")

    assert re.fullmatch(r"distrohub-debian-[0-9a-f]{32}", result.name)
    assert result.network_name == f"{result.name}-net"
    assert docker.create_container.call_args.args[0].name == result.name
    assert docker.ensure_network.call_args.args[0] == result.network_name


def test_returns_successful_provisioning_result() -> None:
    docker = build_docker_mock()
    service = build_service(docker)

    result = service.provision("alpine")

    assert result == ProvisionedContainer(
        container_id="container-id",
        name="distrohub-alpine-fixed",
        network_name="distrohub-alpine-fixed-net",
        distribution=get_distribution("alpine"),
        environment_id=result.environment_id,
        status="running",
    )
    assert isinstance(result.environment_id, UUID)
