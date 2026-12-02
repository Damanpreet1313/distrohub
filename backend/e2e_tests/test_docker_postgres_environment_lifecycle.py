import time
from uuid import UUID, uuid4

from sqlalchemy.orm import Session, sessionmaker

from app.domain.distributions import get_distribution
from app.infrastructure.database.models import Environment
from app.infrastructure.docker.adapter import DockerAdapter
from app.repositories.environment import EnvironmentRepository
from app.repositories.unit_of_work import SqlAlchemyUnitOfWork
from app.services.lifecycle import ContainerLifecycleService
from app.services.provisioning import ProvisioningService
from e2e_tests.conftest import ProvisionedResources


def get_repository(unit_of_work: SqlAlchemyUnitOfWork) -> EnvironmentRepository:
    repository = unit_of_work.environments
    assert repository is not None
    return repository


def fetch_environment(
    session_factory: sessionmaker[Session],
    environment_id: UUID,
) -> Environment | None:
    with SqlAlchemyUnitOfWork(session_factory) as unit_of_work:
        return get_repository(unit_of_work).get_by_id(environment_id)


def wait_for_docker_status(
    docker_adapter: DockerAdapter,
    container_id: str,
    expected_status: str,
    timeout: float = 10.0,
) -> str:
    deadline = time.monotonic() + timeout
    status = docker_adapter.get_container_status(container_id)

    while status != expected_status and time.monotonic() < deadline:
        time.sleep(0.1)
        status = docker_adapter.get_container_status(container_id)

    return status


def assert_persisted_status(
    docker_adapter: DockerAdapter,
    session_factory: sessionmaker[Session],
    environment_id: UUID,
    expected_status: str,
) -> Environment:
    environment = fetch_environment(session_factory, environment_id)
    assert environment is not None
    assert environment.status == expected_status

    docker_status = wait_for_docker_status(
        docker_adapter,
        environment.container_id,
        expected_status,
    )
    assert docker_status == environment.status

    return environment


def fetch_container_attrs(
    docker_adapter: DockerAdapter,
    container_id: str,
) -> dict[str, object]:
    container = docker_adapter._client.containers.get(container_id)
    container.reload()
    return container.attrs


def test_provision_stop_start_restart_with_postgresql(
    docker_adapter: DockerAdapter,
    session_factory: sessionmaker[Session],
    provisioned_resources: ProvisionedResources,
) -> None:
    distribution = get_distribution("alpine")
    container_name = f"distrohub-e2e-{uuid4().hex}"
    network_name = f"{container_name}-net"
    provisioned_resources.network_name = network_name

    def unit_of_work_factory() -> SqlAlchemyUnitOfWork:
        return SqlAlchemyUnitOfWork(session_factory)

    provisioning_service = ProvisioningService(
        docker_adapter,
        unit_of_work_factory,
        name_factory=lambda _: container_name,
    )
    lifecycle_service = ContainerLifecycleService(
        docker_adapter,
        unit_of_work_factory,
    )

    result = provisioning_service.provision(distribution.identifier)
    provisioned_resources.container_id = result.container_id
    provisioned_resources.environment_id = result.environment_id

    environment = fetch_environment(session_factory, result.environment_id)
    assert environment is not None
    assert isinstance(environment.id, UUID)
    assert environment.container_id == result.container_id
    assert environment.container_name == container_name
    assert environment.distribution == distribution.identifier
    assert environment.image_reference == distribution.image_reference
    assert environment.network_name == network_name
    assert environment.status == "running"
    assert environment.created_at.tzinfo is not None
    assert environment.updated_at.tzinfo is not None
    assert (
        wait_for_docker_status(docker_adapter, result.container_id, "running")
        == environment.status
    )

    container_attrs = fetch_container_attrs(docker_adapter, result.container_id)
    host_config = container_attrs["HostConfig"]
    container_config = container_attrs["Config"]

    assert host_config["Privileged"] is False
    assert "ALL" in host_config["CapDrop"]
    assert "no-new-privileges:true" in host_config["SecurityOpt"]
    assert host_config["NanoCpus"] == 500_000_000
    assert host_config["Memory"] == 512 * 1024 * 1024
    assert host_config["MemorySwap"] == host_config["Memory"]
    assert host_config["PidsLimit"] == 128
    assert not host_config.get("Binds")
    assert not host_config.get("Devices")
    assert not host_config.get("DeviceRequests")
    assert not container_attrs.get("Mounts")
    assert container_config["User"] == "1000:1000"

    lifecycle_service.stop_container(result.container_id)
    environment = assert_persisted_status(
        docker_adapter,
        session_factory,
        result.environment_id,
        "exited",
    )

    lifecycle_service.start_container(result.container_id)
    environment = assert_persisted_status(
        docker_adapter,
        session_factory,
        result.environment_id,
        "running",
    )

    lifecycle_service.restart_container(result.container_id)
    environment = assert_persisted_status(
        docker_adapter,
        session_factory,
        result.environment_id,
        "running",
    )

    assert environment.container_id == result.container_id
    assert environment.container_name == container_name
    assert environment.distribution == distribution.identifier
    assert environment.image_reference == distribution.image_reference
    assert environment.network_name == network_name
