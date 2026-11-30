from unittest.mock import Mock

import docker
import pytest
from docker.errors import DockerException

from app.infrastructure.docker.adapter import DockerAdapter
from app.infrastructure.docker.errors import (
    DockerContainerRestartError,
    DockerContainerStatusError,
    DockerContainerStopError,
)


def test_stop_container_stops_container_by_id() -> None:
    client = Mock(spec=docker.DockerClient)
    container = Mock()
    client.containers.get.return_value = container

    DockerAdapter(client).stop_container("container-id")

    client.containers.get.assert_called_once_with("container-id")
    container.stop.assert_called_once_with()


def test_stop_container_raises_safe_error() -> None:
    client = Mock(spec=docker.DockerClient)
    client.containers.get.side_effect = DockerException("internal daemon details")

    with pytest.raises(DockerContainerStopError) as exc_info:
        DockerAdapter(client).stop_container("container-id")

    assert str(exc_info.value) == "Unable to stop Docker container"
    assert "internal" not in str(exc_info.value)
    assert isinstance(exc_info.value.__cause__, DockerException)


def test_restart_container_restarts_container_by_id() -> None:
    client = Mock(spec=docker.DockerClient)
    container = Mock()
    client.containers.get.return_value = container

    DockerAdapter(client).restart_container("container-id")

    client.containers.get.assert_called_once_with("container-id")
    container.restart.assert_called_once_with()


def test_restart_container_raises_safe_error() -> None:
    client = Mock(spec=docker.DockerClient)
    client.containers.get.side_effect = DockerException("internal daemon details")

    with pytest.raises(DockerContainerRestartError) as exc_info:
        DockerAdapter(client).restart_container("container-id")

    assert str(exc_info.value) == "Unable to restart Docker container"
    assert "internal" not in str(exc_info.value)
    assert isinstance(exc_info.value.__cause__, DockerException)


def test_get_container_status_reloads_before_reading_status() -> None:
    class ReloadableContainer:
        def __init__(self) -> None:
            self.status = "created"
            self.reloaded = False

        def reload(self) -> None:
            self.reloaded = True
            self.status = "running"

    client = Mock(spec=docker.DockerClient)
    container = ReloadableContainer()
    client.containers.get.return_value = container

    status = DockerAdapter(client).get_container_status("container-id")

    assert container.reloaded is True
    assert status == "running"
    client.containers.get.assert_called_once_with("container-id")


def test_get_container_status_returns_simple_status_value() -> None:
    client = Mock(spec=docker.DockerClient)
    container = Mock()
    container.status = "exited"
    client.containers.get.return_value = container

    status = DockerAdapter(client).get_container_status("container-id")

    assert status == "exited"
    assert isinstance(status, str)


def test_get_container_status_raises_safe_error_when_lookup_fails() -> None:
    client = Mock(spec=docker.DockerClient)
    client.containers.get.side_effect = DockerException("internal daemon details")

    with pytest.raises(DockerContainerStatusError) as exc_info:
        DockerAdapter(client).get_container_status("container-id")

    assert str(exc_info.value) == "Unable to retrieve Docker container status"
    assert "internal" not in str(exc_info.value)
    assert isinstance(exc_info.value.__cause__, DockerException)


def test_get_container_status_raises_safe_error_when_reload_fails() -> None:
    client = Mock(spec=docker.DockerClient)
    container = Mock()
    container.reload.side_effect = DockerException("internal daemon details")
    client.containers.get.return_value = container

    with pytest.raises(DockerContainerStatusError) as exc_info:
        DockerAdapter(client).get_container_status("container-id")

    assert str(exc_info.value) == "Unable to retrieve Docker container status"
    assert "internal" not in str(exc_info.value)
    assert isinstance(exc_info.value.__cause__, DockerException)
