"""Trusted middleware hooks for the pilot. Never pass tokens or client-selected IDs."""
from contextlib import closing
from dataclasses import dataclass
import math
import sqlite3


@dataclass(frozen=True)
class Session:
    subject: str
    reference: str

    def __post_init__(self):
        if not all(isinstance(value, str) and value.strip() for value in (self.subject, self.reference)):
            raise ValueError("Authenticated session required")


class SessionRegistry:
    """One database per service. All timestamps here are Unix seconds."""

    def __init__(self, database, clock):
        self.database = database
        self.clock = clock
        with closing(sqlite3.connect(database)) as db, db:
            db.execute("""CREATE TABLE IF NOT EXISTS auth_sessions (
                reference TEXT PRIMARY KEY NOT NULL, subject TEXT NOT NULL,
                family TEXT NOT NULL, started REAL NOT NULL, expires REAL NOT NULL,
                revoked INTEGER NOT NULL DEFAULT 0
            )""")
            db.execute("CREATE INDEX IF NOT EXISTS auth_family ON auth_sessions(family)")

    def start(self, session: Session, *, expires_at: float):
        """Call once after independent authentication. A reference must never be reused."""
        with closing(sqlite3.connect(self.database)) as db, db:
            db.execute("BEGIN IMMEDIATE")
            now = self.clock()
            if (type(expires_at) not in (float, int) or not math.isfinite(expires_at)
                    or not now < expires_at):
                raise ValueError("Expected future absolute expiry")
            db.execute("""INSERT INTO auth_sessions(reference,subject,family,started,expires)
                          VALUES(?,?,?,?,?)""",
                       (session.reference, session.subject, session.reference, now, expires_at))

    def active(self, db, session: Session) -> bool:
        """Use the caller's open transaction so logout and mutations serialize."""
        now = self.clock()
        return db.execute("""SELECT 1 FROM auth_sessions WHERE reference=? AND subject=?
                             AND revoked=0 AND started<=? AND expires>?""",
                          (session.reference, session.subject, now, now)).fetchone() is not None

    def rotate(self, session: Session, new_reference: str) -> Session:
        """Replace the current reference without extending the original expiry."""
        successor = Session(session.subject, new_reference)
        with closing(sqlite3.connect(self.database)) as db, db:
            db.execute("BEGIN IMMEDIATE")
            if not self.active(db, session):
                raise PermissionError("Inactive session")
            db.execute("""INSERT INTO auth_sessions(reference,subject,family,started,expires)
                          SELECT ?,subject,family,started,expires FROM auth_sessions
                          WHERE reference=?""", (new_reference, session.reference))
            db.execute("UPDATE auth_sessions SET revoked=1 WHERE reference=?", (session.reference,))
        return successor

    def logout(self, session: Session):
        """Invalidate all rotations even if logout started with the previous reference."""
        with closing(sqlite3.connect(self.database)) as db, db:
            db.execute("""UPDATE auth_sessions SET revoked=1 WHERE family=(
                          SELECT family FROM auth_sessions WHERE reference=? AND subject=?)""",
                       (session.reference, session.subject))
