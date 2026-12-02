from collections.abc import Callable
from types import TracebackType

from sqlalchemy.orm import Session

from app.repositories.environment import EnvironmentRepository


class SqlAlchemyUnitOfWork:
    def __init__(self, session_factory: Callable[[], Session]) -> None:
        self._session_factory = session_factory
        self._session: Session | None = None
        self.environments: EnvironmentRepository | None = None

    def __enter__(self) -> "SqlAlchemyUnitOfWork":
        self._session = self._session_factory()
        self.environments = EnvironmentRepository(self._session)
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc_value: BaseException | None,
        traceback: TracebackType | None,
    ) -> bool:
        session = self._session
        if session is None:
            return False

        try:
            if exc_type is None:
                try:
                    session.commit()
                except Exception:
                    try:
                        session.rollback()
                    except Exception:
                        pass
                    raise
            else:
                session.rollback()
        finally:
            session.close()
            self._session = None
            self.environments = None

        return False
