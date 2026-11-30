import pytest

from app.domain.distributions import (
    Distribution,
    UnknownDistributionError,
    get_distribution,
    list_distributions,
)

SUPPORTED_DISTRIBUTIONS = [
    ("ubuntu", "Ubuntu 24.04", "ubuntu:24.04"),
    ("debian", "Debian Bookworm Slim", "debian:bookworm-slim"),
    ("alpine", "Alpine 3.21", "alpine:3.21"),
]


@pytest.mark.parametrize(
    ("identifier", "display_name", "image_reference"),
    SUPPORTED_DISTRIBUTIONS,
)
def test_get_distribution_returns_supported_distribution(
    identifier: str,
    display_name: str,
    image_reference: str,
) -> None:
    distribution = get_distribution(identifier)

    assert distribution == Distribution(
        identifier=identifier,
        display_name=display_name,
        image_reference=image_reference,
    )


def test_list_distributions_returns_all_supported_distributions() -> None:
    distributions = list_distributions()

    assert distributions == [
        Distribution(
            identifier=identifier,
            display_name=display_name,
            image_reference=image_reference,
        )
        for identifier, display_name, image_reference in SUPPORTED_DISTRIBUTIONS
    ]


def test_list_distributions_returns_a_new_list() -> None:
    first = list_distributions()
    second = list_distributions()

    assert first == second
    assert first is not second


@pytest.mark.parametrize(
    "identifier",
    [
        "centos",
        "fedora",
        "",
        "Ubuntu",
        "ubuntu ",
        "ubuntu:24.04",
        "debian:bookworm-slim",
        "alpine:3.21",
        "nginx:latest",
        "ubuntu:24.04; rm -rf /",
    ],
)
def test_unknown_identifier_raises_controlled_error(identifier: str) -> None:
    with pytest.raises(UnknownDistributionError) as exc_info:
        get_distribution(identifier)

    assert exc_info.value.identifier == identifier
    assert repr(identifier) in str(exc_info.value)


def test_unknown_identifier_error_is_a_lookup_error() -> None:
    with pytest.raises(LookupError):
        get_distribution("centos")


def test_registry_only_exposes_approved_image_references() -> None:
    approved_images = {image for _, _, image in SUPPORTED_DISTRIBUTIONS}

    assert {dist.image_reference for dist in list_distributions()} == approved_images


def test_arbitrary_image_names_are_not_accepted_as_identifiers() -> None:
    for image_reference in ("ubuntu:24.04", "postgres:16", "ghcr.io/evil/image:latest"):
        with pytest.raises(UnknownDistributionError):
            get_distribution(image_reference)
