import hashlib
import secrets
import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime, timedelta
from typing import Any, cast

import psycopg
from psycopg.rows import dict_row

from .config import ROOT
from .schemas import AccountSession, Alert, Currency, HistoryPoint, Offer, Watch, WatchInput


def timestamp() -> str:
    return datetime.now(UTC).isoformat()


def digest(value: str) -> str:
    return hashlib.sha256(value.encode()).hexdigest()


def password_hash(password: str, salt: bytes) -> str:
    return hashlib.scrypt(
        password.encode(), salt=salt, n=16384, r=8, p=2, dklen=32,
    ).hex()


class Storage:
    def __init__(self, url: str):
        self.url = url
        self.postgres = url.startswith(("postgres://", "postgresql://"))

    @contextmanager
    def connect(self) -> Iterator[Any]:
        if self.postgres:
            with psycopg.connect(self.url, row_factory=dict_row, connect_timeout=5) as pg:
                yield pg
        else:
            conn = sqlite3.connect(self.url, timeout=5)
            conn.row_factory = sqlite3.Row
            conn.execute("PRAGMA foreign_keys = ON")
            try:
                with conn:
                    yield conn
            finally:
                conn.close()

    def execute(self, conn: Any, sql: str, *values: object) -> Any:
        return conn.execute(sql.replace("?", "%s") if self.postgres else sql, values)

    def migrate(self) -> None:
        with self.connect() as conn:
            conn.execute("BEGIN IMMEDIATE" if not self.postgres else "SELECT pg_advisory_xact_lock(748102)")
            conn.execute("CREATE TABLE IF NOT EXISTS schema_migrations (version TEXT PRIMARY KEY)")
            applied = {row["version"] for row in conn.execute("SELECT version FROM schema_migrations")}
            for file in sorted((ROOT / "backend" / "migrations").glob("*.sql")):
                if file.name in applied:
                    continue
                for statement in file.read_text(encoding="utf-8").split(";"):
                    if statement.strip():
                        conn.execute(statement)
                self.execute(conn, "INSERT INTO schema_migrations (version) VALUES (?)", file.name)

    def register(self, username: str, password: str) -> AccountSession | None:
        salt = secrets.token_bytes(16)
        encoded = f"{salt.hex()}:{password_hash(password, salt)}"
        with self.connect() as conn:
            inserted = self.execute(
                conn, "INSERT INTO accounts VALUES (?, ?) ON CONFLICT DO NOTHING", username, encoded,
            )
            return self.new_session(conn, username) if inserted.rowcount else None

    def login(self, username: str, password: str) -> AccountSession | None:
        with self.connect() as conn:
            row = self.execute(conn, "SELECT password_hash FROM accounts WHERE username = ?", username).fetchone()
            salt, expected = row["password_hash"].split(":") if row else ("00" * 16, "00" * 32)
            valid = secrets.compare_digest(password_hash(password, bytes.fromhex(salt)), expected)
            return self.new_session(conn, username) if valid and row else None

    def new_session(self, conn: Any, username: str) -> AccountSession:
        token = secrets.token_urlsafe(32)
        expires = datetime.now(UTC) + timedelta(days=7)
        self.execute(conn, "DELETE FROM sessions WHERE expires_at <= ?", timestamp())
        self.execute(conn, "INSERT INTO sessions VALUES (?, ?, ?)", digest(token), username, expires.isoformat())
        return AccountSession(username=username, token=token, expires_at=expires)

    def authenticate(self, token: str) -> str | None:
        with self.connect() as conn:
            row = self.execute(
                conn, "SELECT username FROM sessions WHERE token_hash = ? AND expires_at > ?",
                digest(token), timestamp(),
            ).fetchone()
            return cast(str, row["username"]) if row else None

    def logout(self, token: str) -> None:
        with self.connect() as conn:
            self.execute(conn, "DELETE FROM sessions WHERE token_hash = ?", digest(token))

    def delete_account(self, username: str) -> None:
        with self.connect() as conn:
            self.execute(conn, "DELETE FROM accounts WHERE username = ?", username)

    def watchlist(self, username: str) -> list[Watch]:
        with self.connect() as conn:
            rows = self.execute(
                conn, "SELECT product_id, name, currency, target_minor, alerts_enabled FROM watches "
                "WHERE username = ? ORDER BY name, currency", username,
            )
            return [Watch.model_validate(dict(row)) for row in rows]

    def save(self, username: str, product_id: str, name: str, watch: WatchInput) -> Watch:
        with self.connect() as conn:
            self.execute(
                conn, "INSERT INTO watches (username, product_id, name, currency, target_minor, alerts_enabled) "
                "VALUES (?, ?, ?, ?, ?, ?) ON CONFLICT (username, product_id, currency) DO UPDATE SET "
                "name = excluded.name, last_below = CASE WHEN watches.target_minor = excluded.target_minor "
                "AND watches.alerts_enabled = excluded.alerts_enabled THEN watches.last_below ELSE 0 END, "
                "target_minor = excluded.target_minor, alerts_enabled = excluded.alerts_enabled",
                username, product_id, name, watch.currency, watch.target_minor, int(watch.alerts_enabled),
            )
        return Watch(product_id=product_id, name=name, **watch.model_dump())

    def remove(self, username: str, product_id: str, currency: Currency) -> None:
        with self.connect() as conn:
            self.execute(conn, "DELETE FROM watches WHERE username = ? AND product_id = ? AND currency = ?",
                         username, product_id, currency)

    def observe(self, offers: list[Offer]) -> None:
        with self.connect() as conn:
            for offer in offers:
                if offer.total_minor is None or offer.availability != "in_stock":
                    continue
                self.execute(
                    conn, "INSERT INTO observations VALUES (?, ?, ?, ?, ?, ?, ?) ON CONFLICT DO NOTHING",
                    offer.id, offer.product_id, offer.provider, offer.currency, offer.total_minor,
                    offer.observed_at.astimezone(UTC).isoformat(), offer.source,
                )

    def history(self, product_id: str, currency: Currency) -> list[HistoryPoint]:
        with self.connect() as conn:
            rows = self.execute(
                conn, "SELECT provider, currency, total_minor, observed_at, source FROM observations "
                "WHERE product_id = ? AND currency = ? ORDER BY observed_at DESC, provider LIMIT 200",
                product_id, currency,
            )
            return [HistoryPoint.model_validate(dict(row)) for row in rows]

    def check_alerts(self, offers: list[Offer]) -> None:
        best: dict[tuple[str, str], int] = {}
        for offer in offers:
            if offer.source == "live" and offer.availability == "in_stock" and not offer.stale and offer.total_minor is not None:
                key = (offer.product_id, offer.currency)
                best[key] = min(offer.total_minor, best.get(key, offer.total_minor))
        with self.connect() as conn:
            for (product_id, currency), total in sorted(best.items()):
                account_rows = self.execute(
                    conn, "SELECT username, target_minor, last_below FROM watches "
                    "WHERE product_id = ? AND currency = ? AND alerts_enabled = 1 AND target_minor IS NOT NULL",
                    product_id, currency,
                ).fetchall()
                for row in account_rows:
                    below = int(total <= row["target_minor"])
                    changed = self.execute(
                        conn, "UPDATE watches SET last_below = ? WHERE username = ? AND product_id = ? "
                        "AND currency = ? AND last_below <> ? AND alerts_enabled = 1 AND target_minor = ?",
                        below, row["username"], product_id, currency, below, row["target_minor"],
                    )
                    if below and changed.rowcount:
                        self.execute(conn, "INSERT INTO alerts VALUES (?, ?, ?, ?, ?, ?, 0)",
                                     secrets.token_hex(16), row["username"], product_id, currency, total, timestamp())

    def alerts(self, username: str) -> list[Alert]:
        with self.connect() as conn:
            rows = self.execute(
                conn, "SELECT id, product_id, currency, total_minor, created_at, is_read AS read "
                "FROM alerts WHERE username = ? ORDER BY created_at DESC LIMIT 100", username,
            )
            return [Alert.model_validate(dict(row)) for row in rows]

    def mark_read(self, username: str, alert_id: str) -> bool:
        with self.connect() as conn:
            result = self.execute(
                conn, "UPDATE alerts SET is_read = 1 WHERE username = ? AND id = ?", username, alert_id,
            )
            return bool(result.rowcount)
