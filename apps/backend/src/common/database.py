import asyncio
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import UTC, datetime
from pathlib import Path
from weakref import WeakKeyDictionary

import aiosqlite

# row_number exists because FTS5 links to its source table by a stable integer key.
# Indexed text never changes after insert, so the search index needs only an insert trigger.
SCHEMA = """
CREATE TABLE IF NOT EXISTS articles (
    row_number INTEGER PRIMARY KEY,
    id TEXT NOT NULL UNIQUE,
    url TEXT NOT NULL UNIQUE,
    title TEXT NOT NULL,
    source_name TEXT NOT NULL,
    description TEXT,
    content_snippet TEXT,
    author TEXT,
    image_url TEXT,
    published_at TEXT NOT NULL,
    created_at TEXT NOT NULL,
    topic TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS articles_by_date ON articles (published_at DESC);
CREATE INDEX IF NOT EXISTS articles_by_topic_and_date ON articles (topic, published_at DESC);

CREATE VIRTUAL TABLE IF NOT EXISTS articles_fts USING fts5 (
    title, description, content_snippet,
    content='articles', content_rowid='row_number', tokenize='porter unicode61'
);
CREATE TRIGGER IF NOT EXISTS index_new_article AFTER INSERT ON articles BEGIN
    INSERT INTO articles_fts (rowid, title, description, content_snippet)
    VALUES (new.row_number, new.title, new.description, new.content_snippet);
END;

CREATE TABLE IF NOT EXISTS fetch_runs (
    id TEXT PRIMARY KEY,
    finished_at TEXT NOT NULL,
    is_successful INTEGER NOT NULL,
    new_article_count INTEGER NOT NULL,
    error_code TEXT
);
CREATE INDEX IF NOT EXISTS fetch_runs_by_date ON fetch_runs (finished_at DESC);

CREATE TABLE IF NOT EXISTS author_searches (
    author_name TEXT NOT NULL,
    publisher TEXT NOT NULL,
    summary TEXT,
    source_urls TEXT NOT NULL,
    searched_at TEXT NOT NULL,
    PRIMARY KEY (author_name, publisher)
);
"""

# Added one by one, because CREATE TABLE IF NOT EXISTS leaves an existing table unchanged.
ADDED_ARTICLE_COLUMNS = {
    "is_drone_news": "INTEGER NOT NULL DEFAULT 1",
    "classified_by": "TEXT NOT NULL DEFAULT 'rules'",
    "classification_attempts": "INTEGER NOT NULL DEFAULT 0",
}

# One lock per connection, dropped together with it.
_write_locks: WeakKeyDictionary[aiosqlite.Connection, asyncio.Lock] = WeakKeyDictionary()


async def open_database(path: Path) -> aiosqlite.Connection:
    path.parent.mkdir(parents=True, exist_ok=True)
    connection = await aiosqlite.connect(path)
    connection.row_factory = aiosqlite.Row
    try:
        await connection.executescript(SCHEMA)
        await _add_missing_article_columns(connection)
    except BaseException:
        # An open connection keeps its thread running, which would stop the process from exiting.
        await connection.close()
        raise
    return connection


async def _add_missing_article_columns(db: aiosqlite.Connection) -> None:
    cursor = await db.execute("PRAGMA table_info(articles)")
    existing_columns = {row["name"] for row in await cursor.fetchall()}
    async with transaction(db):
        for name, definition in ADDED_ARTICLE_COLUMNS.items():
            if name not in existing_columns:
                await db.execute(f"ALTER TABLE articles ADD COLUMN {name} {definition}")


@asynccontextmanager
async def transaction(db: aiosqlite.Connection) -> AsyncIterator[None]:
    """Save everything or nothing.

    The app shares one connection, so leftovers of a failed write would be saved by the next one.
    Writes also take turns, because a rollback undoes everything unsaved on the connection,
    including another write in progress. Nesting this would therefore wait forever.
    """
    async with _write_locks.setdefault(db, asyncio.Lock()):
        try:
            yield
        except BaseException:
            await db.rollback()
            raise
        await db.commit()


def to_database_time(moment: datetime) -> str:
    """One fixed UTC format, so sorting the text also sorts by time."""
    utc_moment = moment.astimezone(UTC).replace(microsecond=0, tzinfo=None)
    return f"{utc_moment.isoformat()}Z"
