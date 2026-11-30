from dataclasses import dataclass

from app.domain.distributions import Distribution


@dataclass(frozen=True, slots=True)
class ProvisionedContainer:
    container_id: str
    name: str
    network_name: str
    distribution: Distribution
    status: str = "running"
