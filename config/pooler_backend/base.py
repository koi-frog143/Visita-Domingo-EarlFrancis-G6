"""PostgreSQL test teardown for a Supabase session pooler that retains backends."""
from django.db.backends.postgresql.base import DatabaseWrapper as PostgreSQLWrapper
from django.db.backends.postgresql.creation import DatabaseCreation
from psycopg import sql


class PoolerDatabaseCreation(DatabaseCreation):
    def _destroy_test_db(self, test_database_name, verbosity):
        base = self._get_test_db_name()
        clone = test_database_name.removeprefix(base + "_")
        if test_database_name != base and not (test_database_name.startswith(base + "_") and clone.isdecimal()):
            raise ValueError("Unexpected database selected for test teardown.")
        self.connection.close_pool()
        with self._nodb_cursor() as cursor:
            cursor.execute(sql.SQL("DROP DATABASE {} WITH (FORCE)").format(sql.Identifier(test_database_name)))


class DatabaseWrapper(PostgreSQLWrapper):
    creation_class = PoolerDatabaseCreation
