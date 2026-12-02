from unittest.mock import Mock

import pytest
from sqlalchemy.orm import Session

from app.infrastructure.database.models import Environment
from app.repositories.unit_of_work import SqlAlchemyUnitOfWork


def build_environment() -> Environment:
    return Environment(
        container_id="container-1",
        container_name="distrohub-container-1",
        distribution="ubuntu",
        image_reference="ubuntu:24.04",
        network_name="distrohub-container-1-net",
        status="running",
    )


def test_commits_on_successful_exit_and_closes_session() -> None:
    session = Mock(spec=Session)
    session_factory = Mock(return_value=session)

    with SqlAlchemyUnitOfWork(session_factory) as unit_of_work:
        assert unit_of_work.environments is not None

    session_factory.assert_called_once_with()
    session.commit.assert_called_once_with()
    session.rollback.assert_not_called()
    session.close.assert_called_once_with()


def test_rolls_back_on_exception_and_closes_session() -> None:
    session = Mock(spec=Session)
    session_factory = Mock(return_value=session)

    with pytest.raises(RuntimeError, match="failure"):
        with SqlAlchemyUnitOfWork(session_factory):
            raise RuntimeError("failure")

    session.commit.assert_not_called()
    session.rollback.assert_called_once_with()
    session.close.assert_called_once_with()


def test_rolls_back_when_commit_fails_and_preserves_commit_error() -> None:
    session = Mock(spec=Session)
    commit_error = RuntimeError("commit failed")
    session.commit.side_effect = commit_error
    session_factory = Mock(return_value=session)

    with pytest.raises(RuntimeError, match="commit failed") as exc_info:
        with SqlAlchemyUnitOfWork(session_factory):
            pass

    assert exc_info.value is commit_error
    session.commit.assert_called_once_with()
    session.rollback.assert_called_once_with()
    session.close.assert_called_once_with()


def test_preserves_commit_error_when_rollback_also_fails() -> None:
    session = Mock(spec=Session)
    commit_error = RuntimeError("commit failed")
    session.commit.side_effect = commit_error
    session.rollback.side_effect = RuntimeError("rollback failed")
    session_factory = Mock(return_value=session)

    with pytest.raises(RuntimeError, match="commit failed") as exc_info:
        with SqlAlchemyUnitOfWork(session_factory):
            pass

    assert exc_info.value is commit_error
    session.commit.assert_called_once_with()
    session.rollback.assert_called_once_with()
    session.close.assert_called_once_with()


def test_repository_uses_session_managed_by_unit_of_work() -> None:
    session = Mock(spec=Session)
    session_factory = Mock(return_value=session)
    environment = build_environment()

    with SqlAlchemyUnitOfWork(session_factory) as unit_of_work:
        assert unit_of_work.environments is not None
        unit_of_work.environments.create(environment)

    session.add.assert_called_once_with(environment)
    session.flush.assert_called_once_with()


def test_exception_propagates_without_being_swallowed() -> None:
    class CustomError(Exception):
        pass

    session = Mock(spec=Session)
    session_factory = Mock(return_value=session)
    error = CustomError("boom")

    with pytest.raises(CustomError) as exc_info:
        with SqlAlchemyUnitOfWork(session_factory):
            raise error

    assert exc_info.value is error
    session.rollback.assert_called_once_with()
    session.close.assert_called_once_with()
