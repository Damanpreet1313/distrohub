from collections.abc import Mapping
from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class ContainerSecurityConfig:
    user: str
    privileged: bool
    cap_drop: tuple[str, ...]
    security_opt: tuple[str, ...]
    nano_cpus: int
    mem_limit: str
    pids_limit: int


@dataclass(frozen=True, slots=True)
class ContainerCreateConfig:
    image_reference: str
    name: str
    command: tuple[str, ...]
    network_name: str
    labels: Mapping[str, str]
    security: ContainerSecurityConfig
