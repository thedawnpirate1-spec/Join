"""Fail closed when the release uses a database awaiting migrations."""
from django.db import connection
from django.db.migrations.executor import MigrationExecutor


def require_current_schema():
    executor = MigrationExecutor(connection)
    if executor.migration_plan(executor.loader.graph.leaf_nodes()):
        raise RuntimeError("Join database migrations are pending. Run manage.py migrate before serving.")
