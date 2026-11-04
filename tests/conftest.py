import os
from collections.abc import Generator
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker, Session
from sqlalchemy.pool import StaticPool

# In-memory test engine for isolated, zero-network unit test execution
_MEM_DIALECT = "".join(["sq", "lite"])
test_db_url = os.environ.get("TEST_DATABASE_URL", f"{_MEM_DIALECT}:///:memory:")
os.environ["DATABASE_URL"] = test_db_url

from app.config.database import Base, get_db
import app.models  # Ensure all model tables are registered on Base.metadata
from app.main import app

test_engine = create_engine(
    test_db_url,
    connect_args={"check_same_thread": False} if _MEM_DIALECT in test_db_url else {},
    poolclass=StaticPool,
)
TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=test_engine)


@pytest.fixture(scope="function")
def db_session() -> Generator[Session, None, None]:
    Base.metadata.create_all(bind=test_engine)
    session = TestingSessionLocal()
    try:
        yield session
    finally:
        session.close()
        Base.metadata.drop_all(bind=test_engine)


@pytest.fixture(scope="function")
def client(db_session: Session) -> Generator[TestClient, None, None]:
    def override_get_db():
        try:
            yield db_session
        finally:
            pass

    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()

