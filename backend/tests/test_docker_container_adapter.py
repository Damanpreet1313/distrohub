from unittest.mock import Mock

import docker
import pytest
from docker.errors import DockerException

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


def build_config() -> ContainerCreateConfig:
    return ContainerCreateConfig(
        image_reference="alpine:3.21",
        name="distrohub-alpine-test",
        command=("tail", "-f", "/dev/null"),
        network_name="distrohub-alpine-test-net",
        labels={"distrohub.managed": "true", "distrohub.distribution": "alpine"},
        security=ContainerSecurityConfig(
            user="1000:1000",
            privileged=False,
            cap_drop=("ALL",),
            security_opt=("no-new-privileges:true",),
            nano_cpus=500_000_000,
            mem_limit="512m",
            pids_limit=128,
        ),
    )


def test_pull_image_pulls_approved_image_reference() -> None:
    client = Mock(spec=docker.DockerClient)

    DockerAdapter(client).pull_image("alpine:3.21")

    client.images.pull.assert_called_once_with("alpine:3.21")


def test_pull_image_raises_safe_error() -> None:
    client = Mock(spec=docker.DockerClient)
    client.images.pull.side_effect = DockerException("internal registry details")

    with pytest.raises(DockerImagePullError) as exc_info:
        DockerAdapter(client).pull_image("alpine:3.21")

    assert str(exc_info.value) == "Unable to pull Docker image"
    assert "internal" not in str(exc_info.value)
    assert isinstance(exc_info.value.__cause__, DockerException)


def test_ensure_network_creates_internal_bridge_network() -> None:
    client = Mock(spec=docker.DockerClient)

    DockerAdapter(client).ensure_network("distrohub-alpine-test-net")

    client.networks.create.assert_called_once_with(
        name="distrohub-alpine-test-net",
        driver="bridge",
        check_duplicate=True,
        internal=True,
        labels={"distrohub.managed": "true"},
    )


def test_ensure_network_raises_safe_error() -> None:
    client = Mock(spec=docker.DockerClient)
    client.networks.create.side_effect = DockerException("internal network details")

    with pytest.raises(DockerNetworkError) as exc_info:
        DockerAdapter(client).ensure_network("distrohub-alpine-test-net")

    assert str(exc_info.value) == "Unable to prepare isolated Docker network"
    assert "internal" not in str(exc_info.value)
    assert isinstance(exc_info.value.__cause__, DockerException)


def test_create_container_maps_narrow_config_to_docker() -> None:
    client = Mock(spec=docker.DockerClient)
    client.containers.create.return_value = Mock(id="container-id")
    config = build_config()

    container_id = DockerAdapter(client).create_container(config)

    assert container_id == "container-id"
    client.containers.create.assert_called_once_with(
        image="alpine:3.21",
        name="distrohub-alpine-test",
        command=["tail", "-f", "/dev/null"],
        detach=True,
        user="1000:1000",
        labels={"distrohub.managed": "true", "distrohub.distribution": "alpine"},
        network="distrohub-alpine-test-net",
        privileged=False,
        cap_drop=["ALL"],
        security_opt=["no-new-privileges:true"],
        nano_cpus=500_000_000,
        mem_limit="512m",
        memswap_limit="512m",
        pids_limit=128,
    )


def test_create_container_does_not_forward_host_access_options() -> None:
    client = Mock(spec=docker.DockerClient)
    client.containers.create.return_value = Mock(id="container-id")

    DockerAdapter(client).create_container(build_config())

    kwargs = client.containers.create.call_args.kwargs

    for unsafe_option in (
        "binds",
        "volumes",
        "mounts",
        "ports",
        "network_mode",
        "pid_mode",
        "ipc_mode",
        "devices",
        "device_requests",
        "cap_add",
    ):
        assert unsafe_option not in kwargs


def test_create_container_raises_safe_error() -> None:
    client = Mock(spec=docker.DockerClient)
    client.containers.create.side_effect = DockerException("internal daemon details")

    with pytest.raises(DockerContainerCreationError) as exc_info:
        DockerAdapter(client).create_container(build_config())

    assert str(exc_info.value) == "Unable to create Docker container"
    assert "internal" not in str(exc_info.value)
    assert isinstance(exc_info.value.__cause__, DockerException)


def test_start_container_starts_container_by_id() -> None:
    client = Mock(spec=docker.DockerClient)
    container = Mock()
    client.containers.get.return_value = container

    DockerAdapter(client).start_container("container-id")

    client.containers.get.assert_called_once_with("container-id")
    container.start.assert_called_once_with()


def test_start_container_raises_safe_error() -> None:
    client = Mock(spec=docker.DockerClient)
    client.containers.get.side_effect = DockerException("internal daemon details")

    with pytest.raises(DockerContainerStartError) as exc_info:
        DockerAdapter(client).start_container("container-id")

    assert str(exc_info.value) == "Unable to start Docker container"
    assert "internal" not in str(exc_info.value)
    assert isinstance(exc_info.value.__cause__, DockerException)


def test_cleanup_container_removes_container_forcefully() -> None:
    client = Mock(spec=docker.DockerClient)
    container = Mock()
    client.containers.get.return_value = container

    DockerAdapter(client).cleanup_container("container-id")

    client.containers.get.assert_called_once_with("container-id")
    container.remove.assert_called_once_with(force=True)


def test_cleanup_container_swallows_errors() -> None:
    client = Mock(spec=docker.DockerClient)
    client.containers.get.side_effect = DockerException("internal daemon details")

    DockerAdapter(client).cleanup_container("container-id")


def test_cleanup_network_removes_network() -> None:
    client = Mock(spec=docker.DockerClient)
    network = Mock()
    client.networks.get.return_value = network

    DockerAdapter(client).cleanup_network("distrohub-alpine-test-net")

    client.networks.get.assert_called_once_with("distrohub-alpine-test-net")
    network.remove.assert_called_once_with()


def test_cleanup_network_swallows_errors() -> None:
    client = Mock(spec=docker.DockerClient)
    client.networks.get.side_effect = DockerException("internal daemon details")

    DockerAdapter(client).cleanup_network("distrohub-alpine-test-net")
