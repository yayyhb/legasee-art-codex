"""Re-import a verified v1 text selection into a new local recovery database."""
from contextlib import closing
import sqlite3

from portable_text import digest


SCHEMA = """
PRAGMA foreign_keys=ON;
PRAGMA user_version=2;
CREATE TABLE archive (
    id TEXT PRIMARY KEY CHECK(id='archive-1'), title TEXT NOT NULL,
    locale TEXT NOT NULL CHECK(locale IN ('de','en')), export_id TEXT NOT NULL,
    exported_at TEXT NOT NULL, zip_sha256 TEXT NOT NULL
) STRICT;
CREATE TABLE source_author (
    id TEXT PRIMARY KEY CHECK(id='author-1'),
    role TEXT NOT NULL CHECK(role='exporting_author')
) STRICT;
CREATE TABLE memory (
    id TEXT PRIMARY KEY, archive_id TEXT NOT NULL REFERENCES archive(id),
    position INTEGER NOT NULL UNIQUE, title TEXT NOT NULL,
    date_precision TEXT NOT NULL CHECK(date_precision IN ('year','unknown')),
    occurred_start TEXT, occurred_end TEXT
) STRICT;
CREATE TABLE perspective (
    id TEXT PRIMARY KEY, memory_id TEXT NOT NULL UNIQUE REFERENCES memory(id),
    author_id TEXT NOT NULL REFERENCES source_author(id),
    claim_type TEXT NOT NULL CHECK(claim_type='recollection'),
    language TEXT NOT NULL CHECK(language IN ('de','en')), body TEXT NOT NULL
) STRICT;
CREATE TABLE provenance (
    perspective_id TEXT PRIMARY KEY REFERENCES perspective(id),
    acquisition TEXT NOT NULL CHECK(acquisition='manual_entry'),
    recorded_at TEXT NOT NULL, body_sha256 TEXT NOT NULL
) STRICT;
CREATE TABLE answer_question (
    perspective_id TEXT PRIMARY KEY REFERENCES perspective(id), prompt_id TEXT NOT NULL,
    de TEXT NOT NULL, en TEXT NOT NULL
) STRICT;
"""

READ_BACK = """
SELECT m.id, m.title, m.archive_id AS archiveId, m.date_precision AS datePrecision,
       m.occurred_start AS occurredStart, m.occurred_end AS occurredEnd,
       p.id AS perspectiveId, a.id AS authorId, p.claim_type AS claimType,
       p.body, p.language, s.acquisition, s.recorded_at AS recordedAt, s.body_sha256 AS bodySha256
FROM memory m JOIN perspective p ON p.memory_id=m.id
JOIN source_author a ON a.id=p.author_id AND a.role='exporting_author'
JOIN provenance s ON s.perspective_id=p.id
ORDER BY m.position
"""


def restore_workspace(staging, archive):
    source = staging / "source.zip"
    source.write_bytes(archive.source)
    if source.read_bytes() != archive.source:
        raise ValueError("Source copy differs")
    database = staging / "archive.sqlite3"
    with closing(sqlite3.connect(database)) as db:
        db.executescript(SCHEMA)
        with db:
            db.execute("INSERT INTO archive VALUES ('archive-1',?,?,?,?,?)",
                       (archive.title, archive.locale, archive.export_id, archive.created_at, digest(archive.source)))
            if archive.items:
                db.execute("INSERT INTO source_author VALUES ('author-1','exporting_author')")
            for position, item in enumerate(archive.items):
                db.execute("""INSERT INTO memory VALUES
                    (:id,:archiveId,:position,:title,:datePrecision,:occurredStart,:occurredEnd)""",
                           {**item, "position": position})
                db.execute("""INSERT INTO perspective VALUES
                    (:perspectiveId,:id,:authorId,:claimType,:language,:body)""", item)
                db.execute("""INSERT INTO provenance VALUES
                    (:perspectiveId,:acquisition,:recordedAt,:bodySha256)""", item)
                if "questionPrompt" in item:
                    db.execute("INSERT INTO answer_question VALUES (:perspectiveId,:id,:de,:en)",
                               {"perspectiveId": item["perspectiveId"], **item["questionPrompt"]})

    # Read the committed database independently before publishing it and rendering its rows.
    with closing(sqlite3.connect(database.resolve().as_uri() + "?mode=ro", uri=True)) as db:
        db.row_factory = sqlite3.Row
        rows = [dict(row) for row in db.execute(READ_BACK)]
        questions = {row["perspective_id"]: dict(id=row["prompt_id"], de=row["de"], en=row["en"])
                     for row in db.execute("SELECT * FROM answer_question")}
        for row in rows:
            if row["perspectiveId"] in questions:
                row["questionPrompt"] = questions.pop(row["perspectiveId"])
        if questions or rows != archive.items or db.execute("PRAGMA foreign_key_check").fetchone() is not None:
            raise ValueError("Restored records differ")
    return rows
