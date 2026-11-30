class DockerConnectionError(RuntimeError):
    def __init__(self, message: str = "Unable to connect to Docker Engine") -> None:
        super().__init__(message)


class DockerOperationError(RuntimeError):
    pass


class DockerNetworkError(DockerOperationError):
    def __init__(
        self, message: str = "Unable to prepare isolated Docker network"
    ) -> None:
        super().__init__(message)


class DockerContainerCreationError(DockerOperationError):
    def __init__(self, message: str = "Unable to create Docker container") -> None:
        super().__init__(message)


class DockerContainerStartError(DockerOperationError):
    def __init__(self, message: str = "Unable to start Docker container") -> None:
        super().__init__(message)


class DockerContainerStopError(DockerOperationError):
    def __init__(self, message: str = "Unable to stop Docker container") -> None:
        super().__init__(message)


class DockerContainerRestartError(DockerOperationError):
    def __init__(self, message: str = "Unable to restart Docker container") -> None:
        super().__init__(message)


class DockerContainerStatusError(DockerOperationError):
    def __init__(
        self, message: str = "Unable to retrieve Docker container status"
    ) -> None:
        super().__init__(message)


class DockerImagePullError(DockerOperationError):
    def __init__(self, message: str = "Unable to pull Docker image") -> None:
        super().__init__(message)
