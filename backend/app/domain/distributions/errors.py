class UnknownDistributionError(LookupError):
    def __init__(self, identifier: str) -> None:
        self.identifier = identifier
        super().__init__(f"Unknown distribution identifier: {identifier!r}")
