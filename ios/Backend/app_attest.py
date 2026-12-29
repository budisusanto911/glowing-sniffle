"""Pilot SQLite untuk cart.remove. Session hanya berasal dari middleware autentikasi."""
import base64
from io import BytesIO

import cbor2
from contextlib import contextmanager, closing
from hashlib import sha256
import re
import secrets
import sqlite3
import time

from cryptography import x509
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat
from pyattest.assertion import Assertion
from pyattest.attestation import Attestation
from pyattest.configs.apple import AppleConfig

from session_registry import Session, SessionRegistry


def _key_bytes(key_id):
    if not isinstance(key_id, str) or len(key_id) != 44:
        raise ValueError("Invalid key ID")
    raw = base64.b64decode(key_id, validate=True)
    if len(raw) != 32 or base64.b64encode(raw).decode() != key_id:
        raise ValueError("Invalid key ID")
    return raw


def _digest(operation, body):
    return sha256(b"librarysecurity-v1\ncart.remove\n" + operation.encode("ascii") + b"\n" + body).digest()


def _check_build(auth, category, versions, *, registration):
    # WebAuthn ED bit. This pilot requires signed distribution and build metadata.
    if not auth[32] & 0x80 or bool(auth[32] & 0x40) != registration:
        raise ValueError("Missing signed build metadata")
    if registration:
        length = int.from_bytes(auth[53:55], "big")
        stream = BytesIO(auth[55 + length:])
        if length != 32 or not isinstance(cbor2.load(stream), dict):
            raise ValueError("Invalid credential")
    else:
        stream = BytesIO(auth[37:])
    extensions = cbor2.load(stream)
    if stream.read(1) or not isinstance(extensions, dict):
        raise ValueError("Invalid extensions")
    kind = extensions.get("apple_validation_category_01", extensions.get("validationCategory"))
    version = extensions.get("apple_bundle_version_01", extensions.get("bundleVersion"))
    if (type(kind) is not int or kind != category or version not in versions
            or extensions.get("validationCategory", kind) != kind
            or extensions.get("bundleVersion", version) != version):
        raise ValueError("Unapproved build")


async def _verify_registration(config, challenge, proof, category, versions):
    attestation = Attestation(proof, challenge.encode("ascii"), config)
    await attestation.verify()
    data = attestation.data["data"]
    chain = attestation.data["certs"]
    expected = b"appattest" + bytes(7) if config.production else b"appattestdevelop"
    if (chain.first.dump() != config.root_ca.dump() or data["aaguid"] != expected
            or data["raw"]["fmt"] != "apple-appattest"):
        raise ValueError("Untrusted attestation")
    _check_build(data["raw"]["authData"], category, versions, registration=True)
    key = x509.load_der_x509_certificate(chain.last.dump()).public_key()
    if not isinstance(key, ec.EllipticCurvePublicKey) or not isinstance(key.curve, ec.SECP256R1):
        raise ValueError("Unexpected key type")
    point = key.public_bytes(Encoding.X962, PublicFormat.UncompressedPoint)
    if sha256(point).digest() != config.key_id:
        raise ValueError("Key mismatch")
    return point


class AppAttestCart:
    """Gunakan DB khusus server, satu koneksi per transaksi dan konfigurasi tetap."""
    def __init__(self, database, app_id, *, versions, category=4, production=True, clock=time.time, observe=None):
        if not re.fullmatch(r"[A-Za-z0-9]{10}\.[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)+", app_id):
            raise ValueError("Expected App ID prefix and bundle identifier")
        if type(production) is not bool:
            raise ValueError("Invalid environment")
        if type(category) is not int or category not in ((2, 4, 5) if production else (3,)):
            raise ValueError("Invalid distribution category")
        if not isinstance(versions, (list, tuple, set, frozenset)) or not versions or not all(
                isinstance(v, str) and v for v in versions):
            raise ValueError("Missing allowed build versions")
        self.category, self.versions = category, frozenset(versions)
        self.database, self.app_id, self.production = database, app_id, production
        self.scope = ("prod/" if production else "dev/") + app_id + "/" + str(category)
        self.clock, self.observe = clock, observe
        self.sessions = SessionRegistry(database, clock)
        with closing(sqlite3.connect(database)) as db:
            db.executescript("""
                CREATE TABLE IF NOT EXISTS devices(
                    scope TEXT, kid TEXT, subject TEXT, point BLOB NOT NULL,
                    counter INTEGER DEFAULT 0, revoked INTEGER DEFAULT 0,
                    PRIMARY KEY(scope,kid));
                CREATE TABLE IF NOT EXISTS tickets(
                    id TEXT PRIMARY KEY, scope TEXT, subject TEXT, session TEXT,
                    kid TEXT, item BLOB, expires REAL, used INTEGER DEFAULT 0);
                CREATE TABLE IF NOT EXISTS items(
                    scope TEXT, item BLOB, subject TEXT, PRIMARY KEY(scope,item));
            """)

    @contextmanager
    def _db(self, write=False):
        with closing(sqlite3.connect(self.database)) as db, db:
            db.execute("BEGIN IMMEDIATE" if write else "BEGIN")
            yield db

    def _issue(self, db, session, key_id=None, item=None):
        ticket = secrets.token_urlsafe(24)
        db.execute("INSERT INTO tickets VALUES(?,?,?,?,?,?,?,0)",
                   (ticket, self.scope, session.subject, session.reference, key_id, item, self.clock() + 120))
        return ticket

    def _valid(self, db, session, ticket, kid=None, item=None):
        if not self.sessions.active(db, session):
            return False
        return db.execute("""SELECT 1 FROM tickets WHERE id=? AND scope=? AND subject=?
                             AND session=? AND kid IS ? AND item IS ? AND expires>? AND used=0""",
                          (ticket, self.scope, session.subject, session.reference,
                           kid, item, self.clock())).fetchone() is not None

    def challenge(self, session):
        with self._db(True) as db:
            if not self.sessions.active(db, session):
                raise PermissionError("Inactive session")
            return self._issue(db, session)

    async def register(self, session, challenge, key_id, proof):
        if not isinstance(proof, bytes) or not 0 < len(proof) <= 65536:
            return False
        with self._db() as db:
            if not self._valid(db, session, challenge):
                return False
        try:
            config = AppleConfig(_key_bytes(key_id), self.app_id, self.production)
            point = await _verify_registration(config, challenge, proof, self.category, self.versions)
        except Exception:
            # Never return parser or certificate details to the app.
            return False
        with self._db(True) as db:
            if not self._valid(db, session, challenge):
                return False
            inserted = db.execute("""INSERT INTO devices(scope,kid,subject,point) VALUES(?,?,?,?)
                                     ON CONFLICT(scope,kid) DO NOTHING""",
                                  (self.scope, key_id, session.subject, point))
            if not inserted.rowcount:
                return False
            db.execute("UPDATE tickets SET used=1 WHERE id=?", (challenge,))
        return True

    def revoke(self, session, key_id):
        with self._db(True) as db:
            if not self.sessions.active(db, session):
                raise PermissionError("Inactive session")
            db.execute("UPDATE devices SET revoked=1 WHERE scope=? AND subject=? AND kid=?",
                       (self.scope, session.subject, key_id))

    def _device(self, db, session, key_id):
        return db.execute("SELECT point,counter FROM devices WHERE scope=? AND subject=? AND kid=? AND revoked=0",
                          (self.scope, session.subject, key_id)).fetchone()

    def _owns(self, db, session, body):
        return db.execute("SELECT 1 FROM items WHERE scope=? AND item=? AND subject=?",
                          (self.scope, body, session.subject)).fetchone() is not None

    def issue(self, session, key_id, body):
        if not isinstance(body, bytes) or not re.fullmatch(rb"[a-zA-Z0-9_-]{1,128}", body):
            return None
        with self._db(True) as db:
            if (self.sessions.active(db, session) and self._device(db, session, key_id)
                    and self._owns(db, session, body)):
                return self._issue(db, session, key_id, body)
        return None

    def committed(self, session, operation):
        """True = committed, False = not yet committed, None = unknown or out of scope."""
        with self._db() as db:
            if not self.sessions.active(db, session):
                return None
            row = db.execute("""SELECT used FROM tickets WHERE id=? AND scope=? AND subject=?
                                AND session=? AND item IS NOT NULL""",
                             (operation, self.scope, session.subject, session.reference)).fetchone()
            return None if row is None else bool(row[0])

    def remove(self, session, operation, body, key_id, assertion):
        result = self._remove(session, operation, body, key_id, assertion)
        if self.observe is not None:
            try:
                self.observe(result)
            except Exception:
                pass  # Metrics cannot change an already committed result.
        return result

    def _remove(self, session, operation, body, key_id, assertion):
        if not isinstance(assertion, bytes) or not 0 < len(assertion) <= 4096:
            return "DENY"
        with self._db() as db:
            device = self._device(db, session, key_id)
            if not device or not self._valid(db, session, operation, key_id, body):
                return "DENY"
        try:
            key = ec.EllipticCurvePublicKey.from_encoded_point(ec.SECP256R1(), device[0])
            config = AppleConfig(_key_bytes(key_id), self.app_id, self.production)
            proof = Assertion(assertion, _digest(operation, body), key, config)
            proof.verify()
            if proof.data["rp_id"] != sha256(self.app_id.encode()).digest():
                return "DENY"
            _check_build(proof.data["authenticator_data"], self.category, self.versions, registration=False)
            counter = proof.data["counter"]
        except Exception:
            return "DENY"

        with self._db(True) as db:
            if (not self._valid(db, session, operation, key_id, body)
                    or not self._owns(db, session, body)):
                return "DENY"
            updated = db.execute("""UPDATE devices SET counter=? WHERE scope=? AND subject=?
                                    AND kid=? AND revoked=0 AND counter<?""",
                                 (counter, self.scope, session.subject, key_id, counter))
            if updated.rowcount != 1:
                return "DENY"
            db.execute("UPDATE tickets SET used=1 WHERE id=?", (operation,))
            deleted = db.execute("DELETE FROM items WHERE scope=? AND item=? AND subject=?",
                                 (self.scope, body, session.subject))
            if deleted.rowcount != 1:
                raise RuntimeError("Transaction failed")
        return "ALLOW"
