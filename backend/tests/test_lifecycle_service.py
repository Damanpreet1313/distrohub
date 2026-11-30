from unittest.mock import Mock

import pytest

from app.infrastructure.docker.adapter import DockerAdapter
from app.infrastructure.docker.errors import (
    DockerContainerRestartError,
    DockerContainerStartError,
    DockerContainerStatusError,
    DockerContainerStopError,
)
from app.services.lifecycle import (
    ContainerRestartError,
    ContainerStartError,
    ContainerStatusError,
    ContainerStopError,
)
from app.services.lifecycle.service import ContainerLifecycleService


def build_service() -> tuple[ContainerLifecycleService, Mock]:
    docker = Mock(spec=DockerAdapter)
    return ContainerLifecycleService(docker), docker


def test_starts_container_by_id() -> None:
    service, docker = build_service()

    service.start_container("container-id")

    docker.start_container.assert_called_once_with("container-id")


def test_stops_container_by_id() -> None:
    service, docker = build_service()

    service.stop_container("container-id")

    docker.stop_container.assert_called_once_with("container-id")


def test_restarts_container_by_id() -> None:
    service, docker = build_service()

    service.restart_container("container-id")

    docker.restart_container.assert_called_once_with("container-id")


def test_returns_container_status() -> None:
    service, docker = build_service()
    docker.get_container_status.return_value = "running"

    status = service.get_container_status("container-id")

    assert status == "running"
    assert isinstance(status, str)
    docker.get_container_status.assert_called_once_with("container-id")


@pytest.mark.parametrize(
    (
        "service_method",
        "adapter_method",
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
        (
            "get_container_status",
            "get_container_status",
            DockerContainerStatusError,
            ContainerStatusError,
            "Unable to retrieve container status",
        ),
    ],
)
def test_maps_docker_failures_to_controlled_service_errors(
    service_method: str,
    adapter_method: str,
    docker_error: type[Exception],
    service_error: type[Exception],
    message: str,
) -> None:
    service, docker = build_service()
    getattr(docker, adapter_method).side_effect = docker_error(
        "internal daemon details"
    )

    with pytest.raises(service_error) as exc_info:
        getattr(service, service_method)("container-id")

    assert str(exc_info.value) == message
    assert "internal" not in str(exc_info.value)
    assert isinstance(exc_info.value.__cause__, docker_error)
