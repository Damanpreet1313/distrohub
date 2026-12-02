class ProvisioningError(RuntimeError):
    pass


class ImagePullError(ProvisioningError):
    def __init__(self, message: str = "Unable to pull container image") -> None:
        super().__init__(message)


class ContainerCreationError(ProvisioningError):
    def __init__(self, message: str = "Unable to create container") -> None:
        super().__init__(message)


class ContainerStartupError(ProvisioningError):
    def __init__(self, message: str = "Unable to start container") -> None:
        super().__init__(message)


class EnvironmentPersistenceError(ProvisioningError):
    def __init__(self, message: str = "Unable to persist environment") -> None:
        super().__init__(message)
