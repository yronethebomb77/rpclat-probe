'''SQLite persistence for latency and block freshness samples.'''

from __future__ import annotations

import sqlite3
from dataclasses import dataclass
from pathlib import Path

SCHEMA = '''
CREATE TABLE IF NOT EXISTS samples (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    endpoint TEXT NOT NULL,
    method TEXT NOT NULL,
    latency_ms REAL NOT NULL,
    ok INTEGER NOT NULL,
    error TEXT,
    block_number INTEGER,
    block_hash TEXT,
    block_age_s REAL,
    sampled_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now'))
);
CREATE INDEX IF NOT EXISTS idx_samples_endpoint ON samples(endpoint, id);
'''

@dataclass(frozen=True)
class Sample:
    endpoint: str
    method: str
    latency_ms: float
    ok: bool
    error: str | None = None
    block_number: int | None = None
    block_hash: str | None = None
    block_age_s: float | None = None


def connect(path: str | Path) -> sqlite3.Connection:
    conn = sqlite3.connect(str(path))
    conn.row_factory = sqlite3.Row
    return conn


def init_db(conn: sqlite3.Connection) -> None:
    conn.executescript(SCHEMA)
    conn.commit()


def record_sample(conn: sqlite3.Connection, sample: Sample) -> None:
    conn.execute(
        '''
        INSERT INTO samples (
            endpoint, method, latency_ms, ok, error,
            block_number, block_hash, block_age_s
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        ''',
        (
            sample.endpoint,
            sample.method,
            sample.latency_ms,
            int(sample.ok),
            sample.error,
            sample.block_number,
            sample.block_hash,
            sample.block_age_s,
        ),
    )
    conn.commit()


def _median(values: list[float]) -> float | None:
    if not values:
        return None
    ordered = sorted(values)
    middle = len(ordered) // 2
    if len(ordered) % 2:
        return ordered[middle]
    return (ordered[middle - 1] + ordered[middle]) / 2.0


def summarize(conn: sqlite3.Connection, endpoint: str) -> dict[str, object]:
    rows = conn.execute(
        '''
        SELECT latency_ms, ok, block_number, block_hash, block_age_s
        FROM samples
        WHERE endpoint = ?
        ORDER BY id
        ''',
        (endpoint,),
    ).fetchall()
    successes = [row for row in rows if row['ok']]
    latencies = [row['latency_ms'] for row in successes]
    latest = conn.execute(
        '''
        SELECT block_number, block_hash, block_age_s
        FROM samples
        WHERE endpoint = ? AND ok = 1 AND block_number IS NOT NULL
        ORDER BY id DESC
        LIMIT 1
        ''',
        (endpoint,),
    ).fetchone()
    return {
        'endpoint': endpoint,
        'samples': len(rows),
        'successes': len(successes),
        'failures': len(rows) - len(successes),
        'median_latency_ms': _median(latencies),
        'latest_block': latest['block_number'] if latest else None,
        'latest_hash': latest['block_hash'] if latest else None,
        'latest_age_s': latest['block_age_s'] if latest else None,
    }
