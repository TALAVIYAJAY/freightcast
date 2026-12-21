"""Serverless-safe idempotent schema bootstrap for Vercel + Neon PostgreSQL."""

import logging

from django.db import connection

logger = logging.getLogger(__name__)

_schema_initialized = False

_POSTGRES_SQL = """
CREATE TABLE IF NOT EXISTS routing_tripanalysis (
    id UUID PRIMARY KEY,
    origin_label VARCHAR(255) NOT NULL,
    origin_lat DOUBLE PRECISION NOT NULL,
    origin_lon DOUBLE PRECISION NOT NULL,
    destination_label VARCHAR(255) NOT NULL,
    destination_lat DOUBLE PRECISION NOT NULL,
    destination_lon DOUBLE PRECISION NOT NULL,
    departure_time TIMESTAMPTZ NOT NULL,
    load_weight_lb DOUBLE PRECISION NOT NULL,
    interval_miles SMALLINT NOT NULL DEFAULT 25,
    recommended_route_index SMALLINT NOT NULL DEFAULT 0,
    recommended_summary JSONB NOT NULL DEFAULT '{}'::jsonb,
    routes_payload JSONB NOT NULL DEFAULT '[]'::jsonb,
    heatmap_payload JSONB NOT NULL DEFAULT '{}'::jsonb,
    briefing_text TEXT NOT NULL DEFAULT '',
    briefing_source VARCHAR(32) NOT NULL DEFAULT 'deterministic',
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS routing_tripanalysis_created_at_idx ON routing_tripanalysis (created_at DESC);

CREATE TABLE IF NOT EXISTS routing_weathercache (
    id BIGSERIAL PRIMARY KEY,
    cell_key VARCHAR(64) NOT NULL UNIQUE,
    lat DOUBLE PRECISION NOT NULL,
    lon DOUBLE PRECISION NOT NULL,
    hourly_payload JSONB NOT NULL DEFAULT '{}'::jsonb,
    fetched_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS routing_weathercache_fetched_at_idx ON routing_weathercache (fetched_at);
"""

_SQLITE_SQL = [
    """
    CREATE TABLE IF NOT EXISTS routing_tripanalysis (
        id CHAR(32) PRIMARY KEY,
        origin_label VARCHAR(255) NOT NULL,
        origin_lat REAL NOT NULL,
        origin_lon REAL NOT NULL,
        destination_label VARCHAR(255) NOT NULL,
        destination_lat REAL NOT NULL,
        destination_lon REAL NOT NULL,
        departure_time DATETIME NOT NULL,
        load_weight_lb REAL NOT NULL,
        interval_miles SMALLINT NOT NULL DEFAULT 25,
        recommended_route_index SMALLINT NOT NULL DEFAULT 0,
        recommended_summary TEXT NOT NULL DEFAULT '{}',
        routes_payload TEXT NOT NULL DEFAULT '[]',
        heatmap_payload TEXT NOT NULL DEFAULT '{}',
        briefing_text TEXT NOT NULL DEFAULT '',
        briefing_source VARCHAR(32) NOT NULL DEFAULT 'deterministic',
        created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS routing_weathercache (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        cell_key VARCHAR(64) NOT NULL UNIQUE,
        lat REAL NOT NULL,
        lon REAL NOT NULL,
        hourly_payload TEXT NOT NULL DEFAULT '{}',
        fetched_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
    )
    """,
]


def ensure_schema() -> None:
    """Create tables if missing (idempotent, runs once per serverless container)."""
    global _schema_initialized
    if _schema_initialized:
        return

    try:
        with connection.cursor() as cursor:
            if "postgresql" in connection.vendor:
                cursor.execute(_POSTGRES_SQL)
            else:
                for stmt in _SQLITE_SQL:
                    cursor.execute(stmt)
        _schema_initialized = True
    except Exception as exc:
        logger.warning("Schema bootstrap skipped or failed: %s", exc)
