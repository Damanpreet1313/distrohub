from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class Distribution:
    identifier: str
    display_name: str
    image_reference: str
