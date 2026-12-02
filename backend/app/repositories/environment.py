from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.infrastructure.database.models import Environment


class EnvironmentRepository:
    def __init__(self, session: Session) -> None:
        self._session = session

    def create(self, environment: Environment) -> Environment:
        self._session.add(environment)
        self._session.flush()
        return environment

    def get_by_id(self, environment_id: UUID) -> Environment | None:
        return self._session.scalar(
            select(Environment).where(Environment.id == environment_id)
        )

    def get_by_container_id(self, container_id: str) -> Environment | None:
        return self._session.scalar(
            select(Environment).where(Environment.container_id == container_id)
        )

    def list_all(self) -> list[Environment]:
        return list(self._session.scalars(select(Environment)).all())

    def update_status(self, environment_id: UUID, status: str) -> Environment | None:
        environment = self.get_by_id(environment_id)
        if environment is None:
            return None

        environment.status = status
        self._session.flush()
        return environment

    def delete(self, environment_id: UUID) -> bool:
        environment = self.get_by_id(environment_id)
        if environment is None:
            return False

        self._session.delete(environment)
        self._session.flush()
        return True
