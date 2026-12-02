from datetime import timezone
from uuid import UUID

from sqlalchemy import DateTime
from sqlalchemy.dialects.postgresql import UUID as PostgreSQLUUID

from app.infrastructure.database.models import Environment


def test_table_name() -> None:
    assert Environment.__tablename__ == "environments"


def test_id_uses_application_generated_postgresql_uuid() -> None:
    column = Environment.__table__.c.id

    assert column.primary_key is True
    assert isinstance(column.type, PostgreSQLUUID)
    assert column.type.as_uuid is True
    assert column.default is not None

    generated_id = column.default.arg(None)

    assert isinstance(generated_id, UUID)


def test_required_string_columns_are_not_nullable() -> None:
    column_names = [
        "container_id",
        "container_name",
        "distribution",
        "image_reference",
        "network_name",
        "status",
    ]

    for column_name in column_names:
        assert Environment.__table__.c[column_name].nullable is False


def test_container_id_is_unique_and_indexed() -> None:
    column = Environment.__table__.c.container_id

    assert column.unique is True
    assert column.index is True


def test_timestamps_are_timezone_aware_and_default_to_utc() -> None:
    for column_name in ("created_at", "updated_at"):
        column = Environment.__table__.c[column_name]

        assert isinstance(column.type, DateTime)
        assert column.type.timezone is True
        assert column.nullable is False
        assert column.default is not None
        assert column.default.arg(None).tzinfo == timezone.utc


def test_updated_at_is_set_automatically_on_update() -> None:
    column = Environment.__table__.c.updated_at

    assert column.onupdate is not None
    assert column.onupdate.arg(None).tzinfo == timezone.utc
