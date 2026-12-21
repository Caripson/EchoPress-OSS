from __future__ import annotations

import sqlite3
from contextlib import contextmanager
import time
from pathlib import Path
from typing import Iterable, Optional

# Legacy SQLite access is opt-in for Python callers. The CLI uses the file archive.
_ENABLED: bool = False
_DB_FILE: Optional[Path] = None


def enable_db(path: Path) -> None:
    global _ENABLED, _DB_FILE
    _DB_FILE = Path(path)
    _DB_FILE.parent.mkdir(parents=True, exist_ok=True)
    _ENABLED = True


def is_enabled() -> bool:
    return _ENABLED and _DB_FILE is not None


@contextmanager
def connect() -> Iterable[sqlite3.Connection]:
    if not is_enabled():
        raise RuntimeError("Database not enabled. Call enable_db(path) before connecting.")
    assert _DB_FILE is not None
    con = sqlite3.connect(str(_DB_FILE), timeout=60.0)
    try:
        con.execute("PRAGMA journal_mode=WAL;")
        con.execute("PRAGMA foreign_keys=ON;")
        con.execute("PRAGMA busy_timeout=15000;")
        yield con
        con.commit()
    finally:
        con.close()


def init_db(retries: int = 10, backoff_s: float = 0.5) -> None:
    if not is_enabled():
        return
    last_err: Exception | None = None
    for attempt in range(1, retries + 1):
        try:
            with connect() as con:
                con.executescript("""
                    CREATE TABLE IF NOT EXISTS podcasts (
                        id TEXT PRIMARY KEY,
                        name TEXT NOT NULL,
                        artist TEXT,
                        feed_url TEXT,
                        slug TEXT,
                        country TEXT,
                        artwork_url TEXT,
                        transcribed_at TEXT,
                        created_at TEXT DEFAULT (datetime('now'))
                    );

                    CREATE TABLE IF NOT EXISTS episodes (
                        guid TEXT PRIMARY KEY,
                        podcast_id TEXT NOT NULL,
                        title TEXT,
                        pub_date TEXT,
                        audio_url TEXT,
                        duration TEXT,
                        slug TEXT,
                        transcript_path TEXT,
                        processed_json_path TEXT,
                        transcribed_at TEXT,
                        reviewed_at TEXT,
                        review_published_at TEXT,
                        last_error TEXT,
                        created_at TEXT DEFAULT (datetime('now')),
                        FOREIGN KEY(podcast_id) REFERENCES podcasts(id) ON DELETE CASCADE
                    );

                    CREATE TABLE IF NOT EXISTS rss_feeds (
                        feed_url TEXT PRIMARY KEY,
                        podcast_id TEXT,
                        country TEXT,
                        etag TEXT,
                        last_modified TEXT,
                        raw_xml_path TEXT,
                        status TEXT,
                        last_fetch_at TEXT,
                        next_fetch_at TEXT,
                        fail_count INTEGER DEFAULT 0
                    );

                    CREATE TABLE IF NOT EXISTS fetch_logs (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        feed_url TEXT,
                        status_code INTEGER,
                        bytes INTEGER,
                        duration_ms INTEGER,
                        fetched_at TEXT DEFAULT (datetime('now')),
                        error TEXT
                    );
                    CREATE INDEX IF NOT EXISTS idx_fetch_logs_feed ON fetch_logs(feed_url);

                    CREATE TABLE IF NOT EXISTS feed_overrides (
                        country TEXT NOT NULL,
                        podcast_id TEXT NOT NULL,
                        feed_url TEXT NOT NULL,
                        note TEXT,
                        updated_at TEXT DEFAULT (datetime('now')),
                        PRIMARY KEY (country, podcast_id)
                    );

                    CREATE TABLE IF NOT EXISTS exclusions (
                        country TEXT NOT NULL,
                        podcast_id TEXT,
                        episode_guid TEXT,
                        reason TEXT,
                        expires_at TEXT,
                        updated_at TEXT DEFAULT (datetime('now')),
                        UNIQUE (country, podcast_id, episode_guid)
                    );

                    CREATE TABLE IF NOT EXISTS jobs (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        type TEXT NOT NULL, -- 'transcribe' | 'review'
                        country TEXT,
                        podcast_id TEXT,
                        episode_guid TEXT,
                        payload_json TEXT,
                        status TEXT DEFAULT 'queued', -- queued|in_progress|done|error
                        attempts INTEGER DEFAULT 0,
                        last_error TEXT,
                        scheduled_at TEXT DEFAULT (datetime('now')),
                        created_at TEXT DEFAULT (datetime('now')),
                        updated_at TEXT DEFAULT (datetime('now')),
                        UNIQUE (type, episode_guid)
                    );
                    CREATE INDEX IF NOT EXISTS idx_jobs_status ON jobs(status);

                    CREATE TABLE IF NOT EXISTS frequent_podcasts (
                        country TEXT NOT NULL,
                        podcast_id TEXT NOT NULL,
                        note TEXT,
                        updated_at TEXT DEFAULT (datetime('now')),
                        PRIMARY KEY (country, podcast_id)
                    );
                """)
                return
        except sqlite3.OperationalError as e:
            last_err = e
            if "locked" in str(e).lower() and attempt < retries:
                time.sleep(backoff_s * attempt)
                continue
            raise
    if last_err:
        raise last_err

    # Ensure legacy DBs have the expected episode columns
    try:
        with connect() as con:
            cur = con.execute("PRAGMA table_info(episodes)")
            cols = {row[1] for row in cur.fetchall()}
            if "transcript_path" not in cols:
                con.execute("ALTER TABLE episodes ADD COLUMN transcript_path TEXT")
            if "processed_json_path" not in cols:
                con.execute("ALTER TABLE episodes ADD COLUMN processed_json_path TEXT")
            if "transcribed_at" not in cols:
                con.execute("ALTER TABLE episodes ADD COLUMN transcribed_at TEXT")
            if "reviewed_at" not in cols:
                con.execute("ALTER TABLE episodes ADD COLUMN reviewed_at TEXT")
            if "review_published_at" not in cols:
                con.execute("ALTER TABLE episodes ADD COLUMN review_published_at TEXT")
            if "last_error" not in cols:
                con.execute("ALTER TABLE episodes ADD COLUMN last_error TEXT")
    except Exception:
        # Best-effort migration; ignore if not possible
        pass


def get_feed_meta(feed_url: str) -> dict | None:
    if not is_enabled():
        return None
    with connect() as con:
        cur = con.execute(
            "SELECT feed_url, podcast_id, country, etag, last_modified, raw_xml_path, status, last_fetch_at, next_fetch_at, fail_count FROM rss_feeds WHERE feed_url=?",
            (feed_url,),
        )
        row = cur.fetchone()
        if not row:
            return None
        keys = [
            "feed_url",
            "podcast_id",
            "country",
            "etag",
            "last_modified",
            "raw_xml_path",
            "status",
            "last_fetch_at",
            "next_fetch_at",
            "fail_count",
        ]
        return {k: row[i] for i, k in enumerate(keys)}


def upsert_feed_meta(
    *,
    feed_url: str,
    podcast_id: str | None,
    country: str | None,
    etag: str | None,
    last_modified: str | None,
    raw_xml_path: str | None,
    status: str | None,
    last_fetch_at: str | None,
    next_fetch_at: str | None = None,
    fail_count: int | None = None,
) -> None:
    if not is_enabled():
        return
    with connect() as con:
        con.execute(
            (
                "INSERT INTO rss_feeds (feed_url, podcast_id, country, etag, last_modified, raw_xml_path, status, last_fetch_at, next_fetch_at, fail_count)\n"
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, COALESCE(?, 0))\n"
                "ON CONFLICT(feed_url) DO UPDATE SET\n"
                "  podcast_id=COALESCE(excluded.podcast_id, rss_feeds.podcast_id),\n"
                "  country=COALESCE(excluded.country, rss_feeds.country),\n"
                "  etag=COALESCE(excluded.etag, rss_feeds.etag),\n"
                "  last_modified=COALESCE(excluded.last_modified, rss_feeds.last_modified),\n"
                "  raw_xml_path=COALESCE(excluded.raw_xml_path, rss_feeds.raw_xml_path),\n"
                "  status=COALESCE(excluded.status, rss_feeds.status),\n"
                "  last_fetch_at=COALESCE(excluded.last_fetch_at, rss_feeds.last_fetch_at),\n"
                "  next_fetch_at=COALESCE(excluded.next_fetch_at, rss_feeds.next_fetch_at),\n"
                "  fail_count=COALESCE(excluded.fail_count, rss_feeds.fail_count)"
            ),
            (
                feed_url,
                podcast_id,
                country,
                etag,
                last_modified,
                raw_xml_path,
                status,
                last_fetch_at,
                next_fetch_at,
                fail_count,
            ),
        )


def log_fetch(
    *,
    feed_url: str,
    status_code: int | None,
    bytes_n: int | None,
    duration_ms: int | None,
    error: str | None = None,
) -> None:
    if not is_enabled():
        return
    with connect() as con:
        con.execute(
            "INSERT INTO fetch_logs (feed_url, status_code, bytes, duration_ms, error) VALUES (?, ?, ?, ?, ?)",
            (feed_url, status_code, bytes_n, duration_ms, error),
        )


def enqueue_job(
    *,
    type: str,
    country: str | None,
    podcast_id: str | None,
    episode_guid: str | None,
    payload_json: str | None,
) -> None:
    if not is_enabled():
        return
    with connect() as con:
        con.execute(
            (
                "INSERT OR IGNORE INTO jobs (type, country, podcast_id, episode_guid, payload_json, status)"
                " VALUES (?, ?, ?, ?, ?, 'queued')"
            ),
            (type, country, podcast_id, episode_guid, payload_json),
        )


def claim_next_job(job_type: str) -> dict | None:
    if not is_enabled():
        return None
    with connect() as con:
        cur = con.execute(
            (
                "UPDATE jobs SET status='in_progress', attempts=attempts+1, updated_at=datetime('now')"
                " WHERE id = (SELECT id FROM jobs WHERE status='queued' AND type=? AND scheduled_at<=datetime('now') ORDER BY created_at LIMIT 1)"
                " RETURNING id, type, country, podcast_id, episode_guid, payload_json, attempts"
            ),
            (job_type,),
        )
        row = cur.fetchone()
        if not row:
            return None
        keys = ["id", "type", "country", "podcast_id", "episode_guid", "payload_json", "attempts"]
        return {k: row[i] for i, k in enumerate(keys)}


def complete_job(job_id: int) -> None:
    if not is_enabled():
        return
    with connect() as con:
        con.execute(
            "UPDATE jobs SET status='done', updated_at=datetime('now') WHERE id=?", (job_id,)
        )


def fail_job(job_id: int, error: str | None, backoff_minutes: int = 0) -> None:
    if not is_enabled():
        return
    with connect() as con:
        if backoff_minutes > 0:
            con.execute(
                "UPDATE jobs SET status='queued', last_error=?, updated_at=datetime('now'), scheduled_at=datetime('now', ?) WHERE id=?",
                (error, f"+{backoff_minutes} minutes", job_id),
            )
        else:
            con.execute(
                "UPDATE jobs SET status='error', last_error=?, updated_at=datetime('now') WHERE id=?",
                (error, job_id),
            )


def list_missing(country: str) -> tuple[list[tuple[str, str, str | None]], list[tuple[str, str]]]:
    """Return (missing_transcript, missing_review)
    missing_transcript: [(guid, podcast_id, slug)]
    missing_review: [(guid, slug)] where transcript exists but no review.
    """
    if not is_enabled():
        return [], []
    with connect() as con:
        cur = con.execute(
            "SELECT e.guid, e.podcast_id, e.slug FROM episodes e JOIN podcasts p ON p.id=e.podcast_id WHERE (e.transcript_path IS NULL OR e.transcript_path='') AND (p.country=? OR ? IS NULL)",
            (country, country),
        )
        miss_tr = [(r[0], r[1], r[2]) for r in cur.fetchall()]
        cur = con.execute(
            "SELECT e.guid, e.slug FROM episodes e JOIN podcasts p ON p.id=e.podcast_id WHERE (e.transcript_path IS NOT NULL AND e.transcript_path!='') AND (e.processed_json_path IS NULL OR e.processed_json_path='') AND (p.country=? OR ? IS NULL)",
            (country, country),
        )
        miss_rev = [(r[0], r[1]) for r in cur.fetchall()]
    return miss_tr, miss_rev


def upsert_feed_override(
    *, country: str, podcast_id: str, feed_url: str, note: str | None = None
) -> None:
    if not is_enabled():
        return
    with connect() as con:
        con.execute(
            (
                "INSERT INTO feed_overrides (country, podcast_id, feed_url, note) VALUES (?, ?, ?, ?)\n"
                "ON CONFLICT(country, podcast_id) DO UPDATE SET feed_url=excluded.feed_url, note=COALESCE(excluded.note, feed_overrides.note), updated_at=datetime('now')"
            ),
            (country, podcast_id, feed_url, note),
        )


def fetch_feed_overrides(country: str) -> dict[str, dict[str, str | None]]:
    if not is_enabled():
        return {}
    with connect() as con:
        cur = con.execute(
            "SELECT podcast_id, feed_url, note FROM feed_overrides WHERE country=? ORDER BY podcast_id",
            (country,),
        )
        out: dict[str, dict[str, str | None]] = {}
        for pid, url, note in cur.fetchall():
            out[str(pid)] = {"feedUrl": url, "note": note}
        return out


def upsert_exclusion_podcast(
    *, country: str, podcast_id: str, reason: str | None = None, expires_at: str | None = None
) -> None:
    if not is_enabled():
        return
    with connect() as con:
        con.execute(
            (
                "INSERT INTO exclusions (country, podcast_id, episode_guid, reason, expires_at) VALUES (?, ?, NULL, ?, ?)\n"
                "ON CONFLICT(country, podcast_id, episode_guid) DO UPDATE SET reason=COALESCE(excluded.reason, exclusions.reason), expires_at=COALESCE(excluded.expires_at, exclusions.expires_at), updated_at=datetime('now')"
            ),
            (country, podcast_id, reason, expires_at),
        )


def upsert_exclusion_episode(
    *, country: str, episode_guid: str, reason: str | None = None, expires_at: str | None = None
) -> None:
    if not is_enabled():
        return
    with connect() as con:
        con.execute(
            (
                "INSERT INTO exclusions (country, podcast_id, episode_guid, reason, expires_at) VALUES (?, NULL, ?, ?, ?)\n"
                "ON CONFLICT(country, podcast_id, episode_guid) DO UPDATE SET reason=COALESCE(excluded.reason, exclusions.reason), expires_at=COALESCE(excluded.expires_at, exclusions.expires_at), updated_at=datetime('now')"
            ),
            (country, episode_guid, reason, expires_at),
        )


def fetch_exclusions(country: str) -> tuple[set[str], set[str]]:
    """Return (excluded_podcast_ids, excluded_episode_guids)."""
    if not is_enabled():
        return set(), set()
    with connect() as con:
        cur = con.execute(
            "SELECT podcast_id, episode_guid FROM exclusions WHERE country=?",
            (country,),
        )
        pids: set[str] = set()
        egs: set[str] = set()
        for pid, eg in cur.fetchall():
            if pid:
                pids.add(str(pid))
            if eg:
                egs.add(str(eg))
        return pids, egs


def upsert_frequent_podcast(*, country: str, podcast_id: str, note: str | None = None) -> None:
    if not is_enabled():
        return
    with connect() as con:
        con.execute(
            (
                "INSERT INTO frequent_podcasts (country, podcast_id, note) VALUES (?, ?, ?)\n"
                "ON CONFLICT(country, podcast_id) DO UPDATE SET note=COALESCE(excluded.note, frequent_podcasts.note), updated_at=datetime('now')"
            ),
            (country, podcast_id, note),
        )


def delete_frequent_podcast(*, country: str, podcast_id: str) -> None:
    if not is_enabled():
        return
    with connect() as con:
        con.execute(
            "DELETE FROM frequent_podcasts WHERE country=? AND podcast_id=?",
            (country, podcast_id),
        )


def fetch_frequent(country: str) -> set[str]:
    if not is_enabled():
        return set()
    with connect() as con:
        cur = con.execute(
            "SELECT podcast_id FROM frequent_podcasts WHERE country=? ORDER BY podcast_id",
            (country,),
        )
        return {str(r[0]) for r in cur.fetchall()}


def latest_feed_overrides_update(country: str) -> Optional[str]:
    if not is_enabled():
        return None
    with connect() as con:
        cur = con.execute("SELECT MAX(updated_at) FROM feed_overrides WHERE country=?", (country,))
        row = cur.fetchone()
        return str(row[0]) if row and row[0] else None


def latest_exclusions_update(country: str) -> Optional[str]:
    if not is_enabled():
        return None
    with connect() as con:
        cur = con.execute("SELECT MAX(updated_at) FROM exclusions WHERE country=?", (country,))
        row = cur.fetchone()
        return str(row[0]) if row and row[0] else None


def latest_frequent_update(country: str) -> Optional[str]:
    if not is_enabled():
        return None
    with connect() as con:
        cur = con.execute(
            "SELECT MAX(updated_at) FROM frequent_podcasts WHERE country=?", (country,)
        )
        row = cur.fetchone()
        return str(row[0]) if row and row[0] else None


def delete_exclusion_podcast(*, country: str, podcast_id: str) -> None:
    if not is_enabled():
        return
    with connect() as con:
        con.execute(
            "DELETE FROM exclusions WHERE country=? AND podcast_id=? AND (episode_guid IS NULL OR episode_guid='')",
            (country, podcast_id),
        )


def upsert_podcast(
    *,
    id: str,
    name: str,
    artist: Optional[str],
    feed_url: Optional[str],
    slug: Optional[str],
    country: Optional[str],
    artwork_url: Optional[str],
) -> None:
    if not is_enabled():
        return
    with connect() as con:
        con.execute(
            """
            INSERT INTO podcasts (id, name, artist, feed_url, slug, country, artwork_url)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(id) DO UPDATE SET
              name=excluded.name,
              artist=excluded.artist,
              feed_url=excluded.feed_url,
              slug=excluded.slug,
              country=excluded.country,
              artwork_url=excluded.artwork_url
            """,
            (id, name, artist, feed_url, slug, country, artwork_url),
        )


def mark_podcast_transcribed(podcast_id: str, when_iso: str) -> None:
    if not is_enabled():
        return
    with connect() as con:
        con.execute(
            "UPDATE podcasts SET transcribed_at=? WHERE id=?",
            (when_iso, podcast_id),
        )


def upsert_episode(
    *,
    guid: str,
    podcast_id: str,
    title: Optional[str],
    pub_date: Optional[str],
    audio_url: Optional[str],
    duration: Optional[str],
    slug: Optional[str],
) -> None:
    if not is_enabled():
        return
    with connect() as con:
        con.execute(
            """
            INSERT INTO episodes (guid, podcast_id, title, pub_date, audio_url, duration, slug)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(guid) DO UPDATE SET
              title=excluded.title,
              pub_date=excluded.pub_date,
              audio_url=excluded.audio_url,
              duration=excluded.duration,
              slug=excluded.slug
            """,
            (guid, podcast_id, title, pub_date, audio_url, duration, slug),
        )


def mark_episode_transcribed(guid: str, transcript_path: Optional[str], when_iso: str) -> None:
    if not is_enabled():
        return
    with connect() as con:
        con.execute(
            "UPDATE episodes SET transcribed_at=?, transcript_path=? WHERE guid=?",
            (when_iso, transcript_path, guid),
        )


def mark_episode_reviewed(guid: str, processed_json_path: Optional[str], when_iso: str) -> None:
    if not is_enabled():
        return
    with connect() as con:
        con.execute(
            "UPDATE episodes SET reviewed_at=?, processed_json_path=? WHERE guid=?",
            (when_iso, processed_json_path, guid),
        )


def mark_episode_review_published(guid: str, when_iso: str) -> None:
    if not is_enabled():
        return
    with connect() as con:
        con.execute(
            "UPDATE episodes SET review_published_at=? WHERE guid=?",
            (when_iso, guid),
        )
