"""Reference transaction boundary for a synthetic cart. No HTTP listener or authentication stub."""
from contextlib import closing
import re
import secrets
import sqlite3
import time

from play import Decision, PlayVerifier, request_hash
from session_registry import Session, SessionRegistry

TTL_MS = 120_000


def initialize(path):
    with closing(sqlite3.connect(path)) as db:
        db.executescript("""
            CREATE TABLE IF NOT EXISTS items (id TEXT PRIMARY KEY, owner TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS operations (
                id TEXT PRIMARY KEY, subject TEXT NOT NULL, session_ref TEXT NOT NULL,
                item TEXT NOT NULL, issued INTEGER NOT NULL, applied INTEGER NOT NULL DEFAULT 0
            );
        """)


class CartService:
    def __init__(self, path, verifier: PlayVerifier, clock=lambda: time.time_ns() // 1_000_000,
                 *, observe=None):
        self.path = path
        self.verifier = verifier
        self.clock = clock
        self.observe = observe
        self.sessions = SessionRegistry(path, lambda: self.clock() / 1000)

    def issue(self, session: Session, body: bytes) -> str:
        if not re.fullmatch(rb"[A-Za-z0-9_-]{1,128}", body):
            raise ValueError("Expected an opaque item ID")
        operation = secrets.token_urlsafe(24)
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute("BEGIN IMMEDIATE")
            if not self.sessions.active(db, session):
                raise PermissionError("Inactive session")
            cursor = db.execute("""
                INSERT INTO operations (id, subject, session_ref, item, issued)
                SELECT ?, owner, ?, id, ? FROM items WHERE id=? AND owner=?
            """, (operation, session.reference, self.clock(), body.decode("ascii"), session.subject))
            if cursor.rowcount != 1:
                raise PermissionError("Operation unavailable")
        return operation

    def applied(self, session: Session, operation: str) -> bool:
        with closing(sqlite3.connect(self.path)) as db:
            db.execute("BEGIN")
            if not self.sessions.active(db, session):
                return False
            return db.execute("""
                SELECT 1 FROM operations WHERE id=? AND subject=? AND session_ref=? AND applied=1
            """, (operation, session.subject, session.reference)).fetchone() is not None

    def submit(self, session: Session, operation: str, body: bytes, token: str) -> Decision:
        try:
            decision = self._commit(session, operation, body, token)
        except sqlite3.OperationalError:
            # Check the status of the same operation before attempting a retry.
            decision = Decision.RETRY_LATER
        if self.observe is not None:
            try:
                # Only pass a fixed enum. Consumers should enqueue without blocking.
                self.observe(decision)
            except Exception:
                # Telemetry cannot invalidate a committed transaction.
                pass
        return decision

    def _commit(self, session: Session, operation: str, body: bytes, token: str) -> Decision:
        identity = (operation, session.subject, session.reference)
        with closing(sqlite3.connect(self.path)) as db:
            db.execute("BEGIN")
            if not self.sessions.active(db, session):
                return Decision.DENY
            row = db.execute("""
                SELECT item, issued FROM operations
                WHERE id=? AND subject=? AND session_ref=? AND applied=0
            """, identity).fetchone()
        now = self.clock()
        if not row or row[0].encode("ascii") != body or not 0 <= now - row[1] < TTL_MS:
            return Decision.DENY

        # Avoid holding database locks across a decoding service call.
        verdict = self.verifier.verify(token, request_hash(operation, body), row[1], now)
        if verdict != Decision.ALLOW:
            return verdict
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute("BEGIN IMMEDIATE")
            now = self.clock()
            if not self.sessions.active(db, session):
                return Decision.DENY
            claimed = db.execute("""
                UPDATE operations SET applied=1
                WHERE id=? AND subject=? AND session_ref=? AND applied=0 AND item=?
                  AND issued <= ? AND issued > ?
            """, (*identity, row[0], now, now - TTL_MS))
            if claimed.rowcount != 1:
                return Decision.DENY
            deleted = db.execute("DELETE FROM items WHERE id=? AND owner=?", (row[0], session.subject))
            if deleted.rowcount != 1:
                db.rollback()
                return Decision.DENY
        return Decision.ALLOW
