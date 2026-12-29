"""Non-destructive PostgreSQL connection-pool regression tests.

Run via run-safe-tests.sh. No production database is used.
"""
from __future__ import annotations

import unittest
from unittest.mock import Mock, patch

from psycopg import OperationalError
from psycopg_pool import PoolTimeout

from src.infrastructure import database


class FakeConnection:
    def __init__(self, *, broken=False):
        self.broken = broken
        self.rolled_back = 0
        self.commands = []

    def execute(self, sql, params=None):
        if self.broken:
            raise OperationalError("connection closed")
        self.commands.append(sql)
        return self

    def rollback(self):
        self.rolled_back += 1

    def fetchone(self):
        return {"ok": 1}


class FakePool:
    def __init__(self, conn=None, *, fail=False):
        self.conn = conn or FakeConnection()
        self.fail = fail
        self.given = 0
        self.returned = 0

    def getconn(self):
        if self.fail:
            raise PoolTimeout("couldn't get a connection after 10.00 sec")
        self.given += 1
        return self.conn

    def putconn(self, conn):
        self.returned += 1

    def get_stats(self):
        return {
            "pool_size": 8, "pool_available": 0,
            "requests_waiting": 4, "requests_errors": 2,
        }


class PoolResilienceTest(unittest.TestCase):
    def test_connection_is_returned_exactly_once_even_when_closed_twice(self):
        pool = FakePool()
        with (
            patch.object(database, "using_postgres", return_value=True),
            patch.object(database, "_postgres_pool", return_value=pool),
        ):
            with database.connection() as conn:
                self.assertTrue(conn.execute("SELECT 1"))
            self.assertEqual(1, pool.returned)
            self.assertEqual(1, pool.conn.rolled_back)
            conn.close()
            self.assertEqual(1, pool.returned)

    def test_connection_checkout_timeout_is_safe_and_has_pool_context(self):
        pool = FakePool(fail=True)
        with (
            patch.object(database, "using_postgres", return_value=True),
            patch.object(database, "_postgres_pool", return_value=pool),
        ):
            with self.assertLogs("cop.portal.database", level="ERROR") as captured:
                with self.assertRaises(database.DatabaseUnavailableError) as raised:
                    database.connect()
            self.assertIn("indisponível", str(raised.exception).lower())
            self.assertNotIn("postgresql://", str(raised.exception))
            self.assertEqual(0, pool.returned)
            self.assertTrue(any("requests_waiting" in s for s in captured.output))

    def test_broken_session_is_returned_and_hidden_from_end_users(self):
        pool = FakePool(conn=FakeConnection(broken=True))
        with (
            patch.object(database, "using_postgres", return_value=True),
            patch.object(database, "_postgres_pool", return_value=pool),
        ):
            with self.assertRaises(database.DatabaseUnavailableError):
                database.connect()
        self.assertEqual(1, pool.returned)

    def test_safe_statistics_do_not_create_a_new_pool(self):
        pool = FakePool()
        with (
            patch.object(database, "using_postgres", return_value=True),
            patch.object(database, "_postgres_pool", return_value=pool) as factory,
        ):
            data = database.pool_statistics()
        self.assertEqual(4, data["requests_waiting"])
        self.assertEqual(8, data["pool_size"])
        factory.assert_called_once()

    def test_health_probe_returns_boolean_without_database_url(self):
        pool = FakePool()
        with (
            patch.object(database, "using_postgres", return_value=True),
            patch.object(database, "_postgres_pool", return_value=pool),
        ):
            result = database.database_health_check()
        self.assertEqual("online", result["status"])
        self.assertNotIn("url", result)
        self.assertEqual(1, pool.returned)

    def test_health_probe_fails_cleanly_when_db_is_unavailable(self):
        pool = FakePool(fail=True)
        with (
            patch.object(database, "using_postgres", return_value=True),
            patch.object(database, "_postgres_pool", return_value=pool),
            patch("src.infrastructure.database.logger") as logger,
        ):
            result = database.database_health_check()
        self.assertEqual("unavailable", result["status"])
        self.assertEqual("postgresql", result["backend"])
        self.assertNotIn("password", repr(result))
        logger.error.assert_called()


if __name__ == "__main__":
    unittest.main()
