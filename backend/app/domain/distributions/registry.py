from app.domain.distributions.errors import UnknownDistributionError
from app.domain.distributions.models import Distribution

_SUPPORTED_DISTRIBUTIONS: tuple[Distribution, ...] = (
    Distribution(
        identifier="ubuntu",
        display_name="Ubuntu 24.04",
        image_reference="ubuntu:24.04",
    ),
    Distribution(
        identifier="debian",
        display_name="Debian Bookworm Slim",
        image_reference="debian:bookworm-slim",
    ),
    Distribution(
        identifier="alpine",
        display_name="Alpine 3.21",
        image_reference="alpine:3.21",
    ),
)

_DISTRIBUTIONS_BY_IDENTIFIER: dict[str, Distribution] = {
    distribution.identifier: distribution
    for distribution in _SUPPORTED_DISTRIBUTIONS
}


def get_distribution(identifier: str) -> Distribution:
    try:
        return _DISTRIBUTIONS_BY_IDENTIFIER[identifier]
    except KeyError:
        raise UnknownDistributionError(identifier) from None


def list_distributions() -> list[Distribution]:
    return list(_SUPPORTED_DISTRIBUTIONS)
