
import os

import pytest
from sqlalchemy import create_engine
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session

from backend.app.core.config import settings


@pytest.fixture(scope="session")
def test_engine():
    test_database_name = os.getenv("TEST_DATABASE_NAME")

    if test_database_name != "incident_intelligence_test":
        raise RuntimeError(
            "Tests must use TEST_DATABASE_NAME=incident_intelligence_test."
        )

    test_url = make_url(settings.database_url).set(
        database=test_database_name
    )

    engine = create_engine(
        test_url,
        pool_pre_ping=True,
    )

    try:
        yield engine
    finally:
        engine.dispose()


@pytest.fixture
def db_session(test_engine):
    connection = test_engine.connect()
    transaction = connection.begin()

    session = Session(
        bind=connection,
        autoflush=False,
        autocommit=False,
        join_transaction_mode="create_savepoint",
    )

    try:
        yield session
    finally:
        session.close()
        transaction.rollback()
        connection.close()
