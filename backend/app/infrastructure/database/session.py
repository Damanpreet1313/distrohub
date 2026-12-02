from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, sessionmaker

from app.infrastructure.database.engine import create_database_engine


def create_session_factory(engine: Engine | None = None) -> sessionmaker[Session]:
    return sessionmaker(
        bind=engine if engine is not None else create_database_engine(),
        autocommit=False,
        autoflush=False,
        expire_on_commit=False,
    )
