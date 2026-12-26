"""Shared Postgres connection pool and schema."""
from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool

SCHEMA = """
CREATE EXTENSION IF NOT EXISTS vector;

CREATE TABLE IF NOT EXISTS conversations (
    thread_id UUID PRIMARY KEY,
    visitor_id UUID NOT NULL,
    title TEXT NOT NULL,
    created_at TIMESTAMPTZ NOT NULL,
    updated_at TIMESTAMPTZ NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_conversations_visitor ON conversations(visitor_id, updated_at DESC);

CREATE TABLE IF NOT EXISTS messages (
    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    thread_id UUID NOT NULL REFERENCES conversations(thread_id) ON DELETE CASCADE,
    role TEXT NOT NULL CHECK (role IN ('user', 'assistant')),
    content TEXT NOT NULL,
    sources JSONB NOT NULL DEFAULT '[]',
    contexts JSONB NOT NULL DEFAULT '[]',
    tool_executions JSONB NOT NULL DEFAULT '[]',
    created_at TIMESTAMPTZ NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_messages_thread ON messages(thread_id, id);

CREATE TABLE IF NOT EXISTS documents (
    id UUID PRIMARY KEY,
    visitor_id UUID NOT NULL,
    filename TEXT NOT NULL,
    original_filename TEXT NOT NULL,
    size INTEGER NOT NULL,
    total_pages INTEGER NOT NULL DEFAULT 0,
    total_chunks INTEGER NOT NULL DEFAULT 0,
    upload_time TIMESTAMPTZ NOT NULL,
    status TEXT NOT NULL CHECK (status IN ('processing', 'completed', 'failed')),
    error_message TEXT
);
CREATE INDEX IF NOT EXISTS idx_documents_visitor ON documents(visitor_id, upload_time DESC);

CREATE TABLE IF NOT EXISTS document_chunks (
    document_id UUID NOT NULL REFERENCES documents(id) ON DELETE CASCADE,
    chunk_index INTEGER NOT NULL,
    page INTEGER,
    content TEXT NOT NULL,
    embedding vector NOT NULL,
    PRIMARY KEY (document_id, chunk_index)
);

CREATE TABLE IF NOT EXISTS daily_usage (
    day DATE NOT NULL,
    visitor_id UUID NOT NULL,
    kind TEXT NOT NULL,
    count INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY (day, kind, visitor_id)
);
"""


def create_pool(database_url: str) -> ConnectionPool:
    if not database_url:
        raise ValueError("DATABASE_URL is not configured.")
    pool = ConnectionPool(
        database_url,
        min_size=0,
        max_size=4,
        max_idle=60,
        timeout=15,
        # A sleeping database or a paused server drops idle connections, so test before use.
        check=ConnectionPool.check_connection,
        # Prepared statements do not work through Neon's pooled address.
        kwargs={"row_factory": dict_row, "prepare_threshold": None},
        open=True,
    )
    try:
        with pool.connection() as connection:
            # Two servers may start together; the lock lets only one create the tables at a time.
            connection.execute("SELECT pg_advisory_xact_lock(727001)")
            connection.execute(SCHEMA)
    except Exception:
        pool.close()
        raise
    return pool
