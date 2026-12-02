import uuid
from collections.abc import Callable

from app.domain.distributions import Distribution, get_distribution
from app.infrastructure.database.models import Environment
from app.infrastructure.docker.adapter import DockerAdapter
from app.infrastructure.docker.errors import (
    DockerContainerCreationError,
    DockerContainerStartError,
    DockerImagePullError,
    DockerNetworkError,
)
from app.infrastructure.docker.models import (
    ContainerCreateConfig,
    ContainerSecurityConfig,
)
from app.repositories.unit_of_work import SqlAlchemyUnitOfWork
from app.services.provisioning.errors import (
    ContainerCreationError,
    ContainerStartupError,
    EnvironmentPersistenceError,
    ImagePullError,
)
from app.services.provisioning.models import ProvisionedContainer

CONTAINER_COMMAND = ("tail", "-f", "/dev/null")
CONTAINER_USER = "1000:1000"
CPU_LIMIT_NANO_CPUS = 500_000_000
MEMORY_LIMIT = "512m"
PIDS_LIMIT = 128

ContainerNameFactory = Callable[[str], str]
UnitOfWorkFactory = Callable[[], SqlAlchemyUnitOfWork]


def _default_container_name(identifier: str) -> str:
    return f"distrohub-{identifier}-{uuid.uuid4().hex}"


class ProvisioningService:
    def __init__(
        self,
        docker: DockerAdapter,
        unit_of_work_factory: UnitOfWorkFactory,
        *,
        name_factory: ContainerNameFactory | None = None,
    ) -> None:
        self._docker = docker
        self._unit_of_work_factory = unit_of_work_factory
        self._name_factory = name_factory or _default_container_name

    def provision(self, distribution_identifier: str) -> ProvisionedContainer:
        distribution = get_distribution(distribution_identifier)
        name = self._name_factory(distribution.identifier)
        network_name = f"{name}-net"

        try:
            self._docker.pull_image(distribution.image_reference)
        except DockerImagePullError as exc:
            raise ImagePullError() from exc

        try:
            self._docker.ensure_network(network_name)
        except DockerNetworkError as exc:
            raise ContainerCreationError(
                "Unable to prepare isolated container network"
            ) from exc

        config = self._build_config(distribution, name, network_name)

        try:
            container_id = self._docker.create_container(config)
        except DockerContainerCreationError as exc:
            self._cleanup_network(network_name)
            raise ContainerCreationError() from exc

        try:
            self._docker.start_container(container_id)
        except DockerContainerStartError as exc:
            self._cleanup_container(container_id)
            self._cleanup_network(network_name)
            raise ContainerStartupError() from exc

        try:
            with self._unit_of_work_factory() as unit_of_work:
                repository = unit_of_work.environments
                if repository is None:
                    raise RuntimeError("Environment repository is not available")

                environment = repository.create(
                    Environment(
                        container_id=container_id,
                        container_name=name,
                        distribution=distribution.identifier,
                        image_reference=distribution.image_reference,
                        network_name=network_name,
                        status="running",
                    )
                )
        except Exception as exc:
            self._cleanup_container(container_id)
            self._cleanup_network(network_name)
            raise EnvironmentPersistenceError() from exc

        return ProvisionedContainer(
            container_id=container_id,
            name=name,
            network_name=network_name,
            distribution=distribution,
            environment_id=environment.id,
        )

    def _cleanup_container(self, container_id: str) -> None:
        try:
            self._docker.cleanup_container(container_id)
        except Exception:
            pass

    def _cleanup_network(self, network_name: str) -> None:
        try:
            self._docker.cleanup_network(network_name)
        except Exception:
            pass

    def _build_config(
        self,
        distribution: Distribution,
        name: str,
        network_name: str,
    ) -> ContainerCreateConfig:
        return ContainerCreateConfig(
            image_reference=distribution.image_reference,
            name=name,
            command=CONTAINER_COMMAND,
            network_name=network_name,
            labels={
                "distrohub.managed": "true",
                "distrohub.distribution": distribution.identifier,
            },
            security=ContainerSecurityConfig(
                user=CONTAINER_USER,
                privileged=False,
                cap_drop=("ALL",),
                security_opt=("no-new-privileges:true",),
                nano_cpus=CPU_LIMIT_NANO_CPUS,
                mem_limit=MEMORY_LIMIT,
                pids_limit=PIDS_LIMIT,
            ),
        )
