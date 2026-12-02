class ContainerLifecycleError(RuntimeError):
    pass


class ContainerStartError(ContainerLifecycleError):
    def __init__(self, message: str = "Unable to start container") -> None:
        super().__init__(message)


class ContainerStopError(ContainerLifecycleError):
    def __init__(self, message: str = "Unable to stop container") -> None:
        super().__init__(message)


class ContainerRestartError(ContainerLifecycleError):
    def __init__(self, message: str = "Unable to restart container") -> None:
        super().__init__(message)


class ContainerStatusError(ContainerLifecycleError):
    def __init__(self, message: str = "Unable to retrieve container status") -> None:
        super().__init__(message)


class EnvironmentNotFoundError(ContainerLifecycleError):
    def __init__(self, message: str = "Environment not found") -> None:
        super().__init__(message)


class EnvironmentPersistenceError(ContainerLifecycleError):
    def __init__(self, message: str = "Unable to persist environment") -> None:
        super().__init__(message)
