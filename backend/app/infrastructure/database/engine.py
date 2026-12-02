from sqlalchemy import create_engine
from sqlalchemy.engine import Engine

from app.core.config import get_settings


def create_database_engine(database_url: str | None = None) -> Engine:
    if database_url is None:
        url = get_settings().database_url
    else:
        url = database_url

    if not url:
        raise ValueError("database_url is not configured")

    return create_engine(url, pool_pre_ping=True)
