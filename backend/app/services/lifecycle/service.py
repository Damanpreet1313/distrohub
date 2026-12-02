from collections.abc import Callable
from uuid import UUID

from app.infrastructure.docker.adapter import DockerAdapter
from app.infrastructure.docker.errors import (
    DockerContainerRestartError,
    DockerContainerStartError,
    DockerContainerStatusError,
    DockerContainerStopError,
)
from app.repositories.environment import EnvironmentRepository
from app.repositories.unit_of_work import SqlAlchemyUnitOfWork
from app.services.lifecycle.errors import (
    ContainerLifecycleError,
    ContainerRestartError,
    ContainerStartError,
    ContainerStatusError,
    ContainerStopError,
    EnvironmentNotFoundError,
    EnvironmentPersistenceError,
)

DockerOperation = Callable[[str], None]
UnitOfWorkFactory = Callable[[], SqlAlchemyUnitOfWork]


class ContainerLifecycleService:
    def __init__(
        self,
        docker: DockerAdapter,
        unit_of_work_factory: UnitOfWorkFactory,
    ) -> None:
        self._docker = docker
        self._unit_of_work_factory = unit_of_work_factory

    def start_container(self, container_id: str) -> None:
        self._update_environment_status(
            container_id,
            self._docker.start_container,
            DockerContainerStartError,
            ContainerStartError,
        )

    def stop_container(self, container_id: str) -> None:
        self._update_environment_status(
            container_id,
            self._docker.stop_container,
            DockerContainerStopError,
            ContainerStopError,
        )

    def restart_container(self, container_id: str) -> None:
        self._update_environment_status(
            container_id,
            self._docker.restart_container,
            DockerContainerRestartError,
            ContainerRestartError,
        )

    def get_container_status(self, container_id: str) -> str:
        try:
            return self._docker.get_container_status(container_id)
        except DockerContainerStatusError as exc:
            raise ContainerStatusError() from exc

    def _update_environment_status(
        self,
        container_id: str,
        docker_operation: DockerOperation,
        docker_error: type[Exception],
        operation_error: type[ContainerLifecycleError],
    ) -> None:
        environment_id = self._get_environment_id(container_id)

        try:
            docker_operation(container_id)
        except docker_error as exc:
            raise operation_error() from exc

        try:
            status = self._docker.get_container_status(container_id)
        except DockerContainerStatusError as exc:
            raise ContainerStatusError() from exc

        self._save_status(environment_id, status)

    def _get_environment_id(self, container_id: str) -> UUID:
        try:
            with self._unit_of_work_factory() as unit_of_work:
                repository = self._get_repository(unit_of_work)
                environment = repository.get_by_container_id(container_id)
                if environment is None:
                    raise EnvironmentNotFoundError()
                return environment.id
        except ContainerLifecycleError:
            raise
        except Exception as exc:
            raise EnvironmentPersistenceError() from exc

    def _save_status(self, environment_id: UUID, status: str) -> None:
        try:
            with self._unit_of_work_factory() as unit_of_work:
                repository = self._get_repository(unit_of_work)
                if repository.update_status(environment_id, status) is None:
                    raise EnvironmentPersistenceError()
        except ContainerLifecycleError:
            raise
        except Exception as exc:
            raise EnvironmentPersistenceError() from exc

    def _get_repository(
        self,
        unit_of_work: SqlAlchemyUnitOfWork,
    ) -> EnvironmentRepository:
        repository = unit_of_work.environments
        if repository is None:
            raise RuntimeError("Environment repository is not available")
        return repository
