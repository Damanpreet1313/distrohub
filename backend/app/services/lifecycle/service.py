from app.infrastructure.docker.adapter import DockerAdapter
from app.infrastructure.docker.errors import (
    DockerContainerRestartError,
    DockerContainerStartError,
    DockerContainerStatusError,
    DockerContainerStopError,
)
from app.services.lifecycle.errors import (
    ContainerRestartError,
    ContainerStartError,
    ContainerStatusError,
    ContainerStopError,
)


class ContainerLifecycleService:
    def __init__(self, docker: DockerAdapter) -> None:
        self._docker = docker

    def start_container(self, container_id: str) -> None:
        try:
            self._docker.start_container(container_id)
        except DockerContainerStartError as exc:
            raise ContainerStartError() from exc

    def stop_container(self, container_id: str) -> None:
        try:
            self._docker.stop_container(container_id)
        except DockerContainerStopError as exc:
            raise ContainerStopError() from exc

    def restart_container(self, container_id: str) -> None:
        try:
            self._docker.restart_container(container_id)
        except DockerContainerRestartError as exc:
            raise ContainerRestartError() from exc

    def get_container_status(self, container_id: str) -> str:
        try:
            return self._docker.get_container_status(container_id)
        except DockerContainerStatusError as exc:
            raise ContainerStatusError() from exc
