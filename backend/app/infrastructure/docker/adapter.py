from dataclasses import dataclass
from typing import Any

from docker import DockerClient
from docker.errors import DockerException

from app.infrastructure.docker.errors import (
    DockerConnectionError,
    DockerContainerCreationError,
    DockerContainerRestartError,
    DockerContainerStartError,
    DockerContainerStatusError,
    DockerContainerStopError,
    DockerImagePullError,
    DockerNetworkError,
)
from app.infrastructure.docker.models import ContainerCreateConfig


@dataclass(frozen=True, slots=True)
class DockerEngineVersion:
    version: str
    api_version: str
    min_api_version: str
    os: str
    arch: str


class DockerAdapter:
    def __init__(self, client: DockerClient) -> None:
        self._client = client

    def ping(self) -> bool:
        try:
            return bool(self._client.ping())
        except (DockerException, OSError) as exc:
            raise DockerConnectionError() from exc

    def get_version(self) -> DockerEngineVersion:
        try:
            version: dict[str, Any] = self._client.version()
        except (DockerException, OSError) as exc:
            raise DockerConnectionError(
                "Unable to retrieve Docker Engine version"
            ) from exc

        return DockerEngineVersion(
            version=str(version.get("Version") or ""),
            api_version=str(version.get("ApiVersion") or ""),
            min_api_version=str(version.get("MinAPIVersion") or ""),
            os=str(version.get("Os") or ""),
            arch=str(version.get("Arch") or ""),
        )

    def pull_image(self, image_reference: str) -> None:
        try:
            self._client.images.pull(image_reference)
        except (DockerException, OSError) as exc:
            raise DockerImagePullError() from exc

    def ensure_network(self, name: str) -> None:
        try:
            self._client.networks.create(
                name=name,
                driver="bridge",
                check_duplicate=True,
                internal=True,
                labels={"distrohub.managed": "true"},
            )
        except (DockerException, OSError) as exc:
            raise DockerNetworkError() from exc

    def create_container(self, config: ContainerCreateConfig) -> str:
        security = config.security

        try:
            container = self._client.containers.create(
                image=config.image_reference,
                name=config.name,
                command=list(config.command),
                detach=True,
                user=security.user,
                labels=dict(config.labels),
                network=config.network_name,
                privileged=security.privileged,
                cap_drop=list(security.cap_drop),
                security_opt=list(security.security_opt),
                nano_cpus=security.nano_cpus,
                mem_limit=security.mem_limit,
                memswap_limit=security.mem_limit,
                pids_limit=security.pids_limit,
            )
        except (DockerException, OSError) as exc:
            raise DockerContainerCreationError() from exc

        return str(container.id)

    def start_container(self, container_id: str) -> None:
        try:
            self._client.containers.get(container_id).start()
        except (DockerException, OSError) as exc:
            raise DockerContainerStartError() from exc

    def stop_container(self, container_id: str) -> None:
        try:
            self._client.containers.get(container_id).stop()
        except (DockerException, OSError) as exc:
            raise DockerContainerStopError() from exc

    def restart_container(self, container_id: str) -> None:
        try:
            self._client.containers.get(container_id).restart()
        except (DockerException, OSError) as exc:
            raise DockerContainerRestartError() from exc

    def get_container_status(self, container_id: str) -> str:
        try:
            container = self._client.containers.get(container_id)
            container.reload()
            return str(container.status)
        except (DockerException, OSError) as exc:
            raise DockerContainerStatusError() from exc

    def cleanup_container(self, container_id: str) -> None:
        try:
            self._client.containers.get(container_id).remove(force=True)
        except (DockerException, OSError):
            pass

    def cleanup_network(self, name: str) -> None:
        try:
            self._client.networks.get(name).remove()
        except (DockerException, OSError):
            pass

    def close(self) -> None:
        self._client.close()
