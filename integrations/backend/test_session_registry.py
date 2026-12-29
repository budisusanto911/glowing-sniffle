from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
import threading
import unittest

from session_registry import Session, SessionRegistry


class SessionTest(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.path = Path(temp.name) / "pilot.db"
        self.now = 100
        self.sessions = SessionRegistry(self.path, lambda: self.now)
        self.first = Session("alice", "one")
        self.other = Session("alice", "two")
        for current in (self.first, self.other):
            self.sessions.start(current, expires_at=200)

    def active(self, session):
        with closing(sqlite3.connect(self.path)) as db:
            return self.sessions.active(db, session)

    def test_logout_covers_every_rotation_and_survives_reopen(self):
        second = self.sessions.rotate(self.first, "rotated")
        third = self.sessions.rotate(second, "again")
        self.assertTrue(self.active(third))
        self.sessions.logout(self.first)
        self.sessions.logout(self.first)
        self.sessions = SessionRegistry(self.path, lambda: self.now)
        for old in (self.first, second, third):
            self.assertFalse(self.active(old))
            with self.assertRaises(PermissionError):
                self.sessions.rotate(old, "invalid")
            with self.assertRaises(sqlite3.IntegrityError):
                self.sessions.start(old, expires_at=201)
        self.assertTrue(self.active(self.other))

    def test_cannot_rebind_or_revoke_another_subject(self):
        wrong = Session("bob", self.first.reference)
        self.assertFalse(self.active(wrong))
        self.sessions.logout(wrong)
        with self.assertRaises(sqlite3.IntegrityError):
            self.sessions.start(wrong, expires_at=200)
        with self.assertRaises(PermissionError):
            self.sessions.rotate(wrong, "no")
        self.assertTrue(self.active(self.first))

    def test_failed_rotation_keeps_original_active(self):
        with self.assertRaises(sqlite3.IntegrityError):
            self.sessions.rotate(self.first, self.other.reference)
        self.assertTrue(self.active(self.first))
        self.assertTrue(self.active(self.other))

    def test_absolute_expiration(self):
        self.now = 199
        next_session = self.sessions.rotate(self.first, "rotated")
        self.assertTrue(self.active(next_session))
        self.now = 200
        self.assertFalse(self.active(next_session))
        with self.assertRaises(PermissionError):
            self.sessions.rotate(next_session, "later")
        for expiry in (True, 200, float("nan"), float("inf"), "201"):
            with self.assertRaises(ValueError):
                self.sessions.start(Session("alice", "invalid"), expires_at=expiry)

    def test_concurrent_logout_cannot_leave_successor_active(self):
        barrier = threading.Barrier(2)
        def renew():
            barrier.wait(timeout=5)
            try:
                self.sessions.rotate(self.first, "racing")
            except PermissionError:
                pass  # Logout committed first.
        with ThreadPoolExecutor(max_workers=1) as pool:
            task = pool.submit(renew)
            barrier.wait(timeout=5)
            self.sessions.logout(self.first)
            task.result(timeout=10)
        self.assertFalse(self.active(self.first))
        self.assertFalse(self.active(Session("alice", "racing")))
        self.assertTrue(self.active(self.other))
