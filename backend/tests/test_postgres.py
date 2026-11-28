import importlib.util
import os
from concurrent.futures import ThreadPoolExecutor
import pytest
from fastapi.testclient import TestClient
from app.config import Settings
from app.main import create_app
from app.postgres import PostgresPool, PostgresCatalogReader, PostgresUserReader, StorageUnavailable, SchemaNotReady


def test_postgresql_never_falls_back():
    with pytest.raises(ValueError): Settings(storage_mode="postgresql")
    with pytest.raises(SchemaNotReady):
        create_app(Settings(storage_mode="postgresql",database_url="postgresql://placeholder.invalid/unused"))
    assert TestClient(create_app(Settings(mode="test"))).get("/ready").json()["production_ready"] is False


def test_missing_driver_is_explicit(monkeypatch):
    if importlib.util.find_spec("psycopg_pool") is not None: pytest.skip("Driver installed: covered by database tests")
    with pytest.raises(StorageUnavailable,match="manually"):
        PostgresPool("postgresql://not-used.invalid/test")


@pytest.fixture
def database_url():
    url=os.getenv("TEST_DATABASE_URL", "")
    if not url or os.getenv("AXO_ALLOW_TEST_DATABASE")!="true":
        pytest.skip("No explicitly authorized isolated TEST_DATABASE_URL; no PostgreSQL persistence verified")
    if url==os.getenv("DATABASE_URL"):
        pytest.fail("TEST_DATABASE_URL must differ from runtime DATABASE_URL")
    pytest.importorskip("psycopg",reason="Install PostgreSQL dependencies manually")
    pytest.importorskip("psycopg_pool",reason="Install PostgreSQL dependencies manually")
    return url


def test_postgresql_read_catalog_equivalence_and_reconnect(database_url):
    from app.catalog import load_catalog
    with PostgresPool(database_url) as pool:
        assert pool.ready()
        items=PostgresCatalogReader(pool).exercises()
        assert {e.id for e in items}=={e.id for e in load_catalog()}, "Approved test catalog must be populated by DB owner"
    with PostgresPool(database_url) as restarted:
        assert {e.id for e in PostgresCatalogReader(restarted).exercises()}=={e.id for e in items}


def test_postgresql_rollback_and_parameterization(database_url):
    with PostgresPool(database_url) as pool:
        with pytest.raises(StorageUnavailable):
            with pool.transaction() as c: c.execute("SELECT 1/0")
        assert pool.ready()
        assert PostgresUserReader(pool).get("' OR 1=1 --") is None


def test_postgresql_concurrent_readers(database_url):
    with PostgresPool(database_url) as pool:
        with ThreadPoolExecutor(max_workers=4) as executor:
            assert all(executor.map(lambda _:pool.ready(),range(8)))


@pytest.mark.parametrize("contract",["attempt_idempotency_and_unique_xp","diagnostic_history_and_finalization","sessions_and_hints","invitation_join_capacity","comprehension_and_assignments"])
def test_postgresql_write_contract_blocked(contract):
    pytest.skip("Write integration blocked by unapproved/missing schema contracts: "+contract)
