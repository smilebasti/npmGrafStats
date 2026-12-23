"""AbuseIPDB checker with SQLite WAL-mode cache (thread-safe)."""

import json
import logging
import os
import sqlite3
import threading
import time

import requests
from typing import Optional

from config import ABUSEIP_CACHE_DB, ABUSEIP_CACHE_JSON, DEFAULT_CACHE_TTL_HOURS, DATA_DIR

logger = logging.getLogger(__name__)

# How often expired cache entries are purged while running (seconds)
CLEANUP_INTERVAL = 3600
# Pause after HTTP 429 when AbuseIPDB sends no usable reset header (seconds)
DEFAULT_RATE_LIMIT_PAUSE = 3600
# Temporary API errors (timeout, 5xx) are remembered this long before asking again (seconds)
TRANSIENT_ERROR_CACHE = 3600
# How often the lookup statistics are logged (seconds)
STATS_INTERVAL = 3600
# Max. time a thread waits for another thread that is already looking up the same IP (seconds)
INFLIGHT_WAIT = 15

_CREATE_TABLE = """
CREATE TABLE IF NOT EXISTS abuse_cache (
    ip TEXT PRIMARY KEY,
    confidence_score INTEGER,
    total_reports INTEGER,
    data_json TEXT,
    fetched_at REAL
)
"""


class AbuseChecker:
    def __init__(self, api_key: str | None, cache_ttl_hours: float = DEFAULT_CACHE_TTL_HOURS):
        self._api_key = api_key
        self._ttl_hours = cache_ttl_hours
        self._ttl_seconds = cache_ttl_hours * 3600
        self._conn: sqlite3.Connection | None = None
        self._lock = threading.Lock()
        self._last_cleanup = 0.0
        self._blocked_until = 0.0
        # IPs currently being looked up: other threads wait instead of calling the API again
        self._inflight: dict[str, threading.Event] = {}
        self._stats = self._new_stats()
        self._last_stats_log = time.time()
        if not api_key:
            logger.info("AbuseIPDB disabled (no API key)")
            return
        self._init_db()

    def _init_db(self):
        os.makedirs(DATA_DIR, exist_ok=True)
        self._conn = sqlite3.connect(ABUSEIP_CACHE_DB, check_same_thread=False)
        self._conn.execute("PRAGMA journal_mode=WAL")
        self._conn.execute(_CREATE_TABLE)
        self._conn.commit()
        self._migrate_json_cache()
        self._cleanup_expired()

    def _migrate_json_cache(self):
        """Migrate existing JSON cache to SQLite on first run."""
        if not os.path.isfile(ABUSEIP_CACHE_JSON):
            return
        try:
            with open(ABUSEIP_CACHE_JSON, "r") as f:
                data = json.load(f)
            count = 0
            for ip, entry in data.items():
                ts = entry.get("timestamp", 0)
                d = entry.get("data", {})
                self._conn.execute(
                    "INSERT OR IGNORE INTO abuse_cache (ip, confidence_score, total_reports, data_json, fetched_at) VALUES (?, ?, ?, ?, ?)",
                    (ip, d.get("abuseConfidenceScore", 0), d.get("totalReports", 0), json.dumps(d), ts),
                )
                count += 1
            self._conn.commit()
            # Rename old file
            os.rename(ABUSEIP_CACHE_JSON, ABUSEIP_CACHE_JSON + ".migrated")
            logger.info("Migrated %d entries from JSON cache to SQLite", count)
        except Exception as e:
            logger.warning("JSON cache migration failed: %s", e)

    def _cleanup_expired(self):
        """Delete cache entries older than the TTL. Safe to call from any thread."""
        if not self._conn:
            return
        cutoff = time.time() - self._ttl_seconds
        with self._lock:
            cur = self._conn.execute("DELETE FROM abuse_cache WHERE fetched_at < ?", (cutoff,))
            self._conn.commit()
            self._last_cleanup = time.time()
        logger.info("Cleaned up %d expired abuse cache entries (older than %gh)", cur.rowcount, self._ttl_hours)

    def _maybe_cleanup(self):
        if time.time() - self._last_cleanup >= CLEANUP_INTERVAL:
            self._cleanup_expired()

    @staticmethod
    def _rate_limit_pause(resp: requests.Response) -> float:
        """Seconds to wait after a 429, based on AbuseIPDB's headers."""
        retry_after = resp.headers.get("Retry-After")
        if retry_after:
            try:
                return max(float(retry_after), 1.0)
            except ValueError:
                pass
        reset = resp.headers.get("X-RateLimit-Reset")
        if reset:
            try:
                return max(float(reset) - time.time(), 1.0)
            except ValueError:
                pass
        return DEFAULT_RATE_LIMIT_PAUSE

    @property
    def enabled(self) -> bool:
        return self._api_key is not None

    @staticmethod
    def _new_stats() -> dict:
        return {"day": time.strftime("%Y-%m-%d"), "api_calls": 0, "cache_hits": 0,
                "errors": 0, "skipped_rate_limit": 0}

    def _count(self, key: str):
        with self._lock:
            if self._stats["day"] != time.strftime("%Y-%m-%d"):
                self._stats = self._new_stats()
            self._stats[key] += 1

    def _maybe_log_stats(self):
        if time.time() - self._last_stats_log < STATS_INTERVAL:
            return
        self._last_stats_log = time.time()
        s = dict(self._stats)
        logger.info("AbuseIPDB today (%s): api_calls=%d cache_hits=%d errors=%d skipped_rate_limit=%d",
                    s["day"], s["api_calls"], s["cache_hits"], s["errors"], s["skipped_rate_limit"])

    def _cached(self, ip: str) -> Optional[tuple[int, int]]:
        cutoff = time.time() - self._ttl_seconds
        with self._lock:
            row = self._conn.execute(
                "SELECT confidence_score, total_reports FROM abuse_cache WHERE ip = ? AND fetched_at >= ?",
                (ip, cutoff),
            ).fetchone()
        return (row[0], row[1]) if row else None

    def _store(self, ip: str, cs: int, tr: int, data: dict, fetched_at: float):
        with self._lock:
            self._conn.execute(
                "INSERT OR REPLACE INTO abuse_cache (ip, confidence_score, total_reports, data_json, fetched_at) VALUES (?, ?, ?, ?, ?)",
                (ip, cs, tr, json.dumps(data), fetched_at),
            )
            self._conn.commit()

    def check(self, ip: str) -> tuple[int, int]:
        """Returns (confidence_score, total_reports). (0, 0) if unavailable."""
        if not self._api_key or not self._conn:
            return 0, 0

        self._maybe_cleanup()
        self._maybe_log_stats()

        hit = self._cached(ip)
        if hit:
            logger.debug("AbuseIPDB cache HIT for %s", ip)
            self._count("cache_hits")
            return hit

        # Rate limit reached earlier: don't call the API until it resets
        if time.time() < self._blocked_until:
            logger.debug("AbuseIPDB rate limited, skipping lookup for %s", ip)
            self._count("skipped_rate_limit")
            return 0, 0

        # Only one lookup per IP at a time: e.g. a bot scanning several hosts at once
        # hits several log watcher threads simultaneously
        with self._lock:
            event = self._inflight.get(ip)
            owner = event is None
            if owner:
                event = threading.Event()
                self._inflight[ip] = event
        if not owner:
            event.wait(INFLIGHT_WAIT)
            hit = self._cached(ip)
            if hit:
                self._count("cache_hits")
                return hit
            return 0, 0

        try:
            return self._fetch(ip)
        finally:
            with self._lock:
                self._inflight.pop(ip, None)
            event.set()

    def _fetch(self, ip: str) -> tuple[int, int]:
        logger.debug("AbuseIPDB cache MISS for %s", ip)
        self._count("api_calls")
        now = time.time()
        try:
            resp = requests.get(
                "https://api.abuseipdb.com/api/v2/check",
                params={"ipAddress": ip, "maxAgeInDays": "90"},
                headers={"Accept": "application/json", "Key": self._api_key},
                timeout=10,
            )
        except Exception as e:
            # Network error / timeout: remember briefly instead of asking again on every request
            self._count("errors")
            logger.warning("AbuseIPDB API error for %s: %s", ip, e)
            self._store(ip, 0, 0, {"error": str(e)[:200]}, now - max(0.0, self._ttl_seconds - TRANSIENT_ERROR_CACHE))
            return 0, 0

        if resp.status_code == 429:
            pause = self._rate_limit_pause(resp)
            with self._lock:
                already_blocked = time.time() < self._blocked_until
                self._blocked_until = max(self._blocked_until, time.time() + pause)
            if not already_blocked:
                logger.warning("AbuseIPDB rate limit reached, pausing lookups for %.0f min "
                               "(abuse scores are written as 0 meanwhile)", pause / 60)
            return 0, 0

        if resp.status_code >= 400:
            self._count("errors")
            logger.warning("AbuseIPDB API error for %s: HTTP %d", ip, resp.status_code)
            # 4xx (e.g. 422 for an address AbuseIPDB cannot check) won't change: cache like a result.
            # 5xx is temporary: ask again after TRANSIENT_ERROR_CACHE.
            fetched_at = now if resp.status_code < 500 else now - max(0.0, self._ttl_seconds - TRANSIENT_ERROR_CACHE)
            self._store(ip, 0, 0, {"error": f"HTTP {resp.status_code}"}, fetched_at)
            return 0, 0

        try:
            api_data = resp.json().get("data", {})
        except ValueError as e:
            self._count("errors")
            logger.warning("AbuseIPDB API error for %s: invalid JSON (%s)", ip, e)
            self._store(ip, 0, 0, {"error": "invalid JSON"}, now - max(0.0, self._ttl_seconds - TRANSIENT_ERROR_CACHE))
            return 0, 0
        cs = api_data.get("abuseConfidenceScore", 0)
        tr = api_data.get("totalReports", 0)
        self._store(ip, cs, tr, api_data, now)
        return cs, tr

    def close(self):
        if self._conn:
            self._conn.close()
