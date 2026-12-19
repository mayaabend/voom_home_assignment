from datetime import UTC, datetime
from pathlib import Path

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
"""


async def open_database(path: Path) -> aiosqlite.Connection:
    path.parent.mkdir(parents=True, exist_ok=True)
    connection = await aiosqlite.connect(path)
    connection.row_factory = aiosqlite.Row
    await connection.executescript(SCHEMA)
    return connection


def to_database_time(moment: datetime) -> str:
    """One fixed UTC format, so sorting the text also sorts by time."""
    return moment.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
