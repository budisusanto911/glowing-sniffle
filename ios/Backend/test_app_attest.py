"""Ephemeral test CA and keys. Never distribute any test trust anchor in the SDK."""
import asyncio
import base64
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from hashlib import sha256
from pathlib import Path
import sqlite3
import tempfile
import unittest
from unittest.mock import patch, PropertyMock

import cbor2
from asn1crypto.x509 import Certificate
from cryptography import x509
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat
from pyattest.configs.apple import AppleConfig

import app_attest
from app_attest import AppAttestCart, Session, _digest

APP = "12345ABCDE.com.example.cart"
A = Session("alice", "session-a")
B = Session("bob", "session-b")
OTHER = Session("alice", "other")
ITEM = b"item-42"
SECOND = b"item-43"


def certificate(subject, public, issuer, signer, nonce=None):
    now = datetime.now(timezone.utc)
    name = lambda text: x509.Name([x509.NameAttribute(x509.NameOID.COMMON_NAME, text)])
    ca = nonce is None
    cert = (x509.CertificateBuilder().subject_name(name(subject)).issuer_name(name(issuer))
            .serial_number(x509.random_serial_number()).public_key(public)
            .not_valid_before(now - timedelta(minutes=1)).not_valid_after(now + timedelta(hours=1))
            .add_extension(x509.BasicConstraints(ca, None), True)
            .add_extension(x509.KeyUsage(True, False, False, False, False, ca, ca, False, False), True))
    if not ca:
        extension = x509.UnrecognizedExtension(x509.ObjectIdentifier("1.2.840.113635.100.8.2"),
                                                b"\x30\x24\xa1\x22\x04\x20" + nonce)
        cert = cert.add_extension(extension, False)
    return cert.sign(signer, hashes.SHA256()).public_bytes(Encoding.DER)


class CartTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.path = Path(temp.name) / "pilot.db"
        self.now, self.events = 100, []
        self.cart = AppAttestCart(self.path, APP, versions={"42"}, clock=lambda: self.now, observe=self.events.append)
        for session in (A, B, OTHER):
            self.cart.sessions.start(session, expires_at=700)
        self.root = ec.generate_private_key(ec.SECP256R1())
        self.anchor = Certificate.load(certificate("Test", self.root.public_key(), "Test", self.root))
        self.key = ec.generate_private_key(ec.SECP256R1())
        point = self.key.public_key().public_bytes(Encoding.X962, PublicFormat.UncompressedPoint)
        self.kid = base64.b64encode(sha256(point).digest()).decode()
        with self.cart._db(True) as db:
            db.executemany("INSERT INTO items VALUES(?,?,?)", [
                (self.cart.scope, ITEM, A.subject), (self.cart.scope, SECOND, A.subject),
                (self.cart.scope, b"other", B.subject)])

    def attestation(self, challenge, *, dev=False, app=APP, category=4, version='42'):
        point = self.key.public_key().public_numbers()
        cose = cbor2.dumps({1: 2, 3: -7, -1: 1, -2: point.x.to_bytes(32), -3: point.y.to_bytes(32)})
        guid = b"appattestdevelop" if dev else b"appattest" + bytes(7)
        data = (sha256(app.encode()).digest() + b"\xc1" + bytes(4) + guid + b"\x00\x20"
                + base64.b64decode(self.kid) + cose
                + cbor2.dumps({"apple_validation_category_01": category, "apple_bundle_version_01": version}))
        nonce = sha256(data + sha256(challenge.encode()).digest()).digest()
        leaf = certificate("Device", self.key.public_key(), "Test", self.root, nonce)
        return cbor2.dumps({"fmt": "apple-appattest", "authData": data,
                            "attStmt": {"x5c": [leaf], "receipt": b"fixture"}})

    def register(self, session, challenge, proof):
        with patch.object(AppleConfig, "root_ca", new_callable=PropertyMock, return_value=self.anchor):
            return asyncio.run(self.cart.register(session, challenge, self.kid, proof))

    def prepare(self):
        challenge = self.cart.challenge(A)
        self.assertTrue(self.register(A, challenge, self.attestation(challenge)))
        operation = self.cart.issue(A, self.kid, ITEM)
        self.assertIsNotNone(operation)
        return operation

    def sign(self, operation, body=ITEM, counter=1, *, app=APP, key=None, category=4, version="42"):
        auth = sha256(app.encode()).digest() + b"\x80" + counter.to_bytes(4, "big")
        auth += cbor2.dumps({"validationCategory": category, "bundleVersion": version})
        digest = sha256(b"librarysecurity-v1\ncart.remove\n" + operation.encode() + b"\n" + body).digest()
        signature = (key or self.key).sign(sha256(auth + digest).digest(), ec.ECDSA(hashes.SHA256()))
        return cbor2.dumps({"signature": signature, "authenticatorData": auth})

    def remove(self, op, proof, session=A, body=ITEM):
        return self.cart.remove(session, op, body, self.kid, proof)

    def check_state(self, counter=0, owner=A):
        with self.cart._db() as db:
            self.assertEqual(db.execute("SELECT counter FROM devices").fetchone(), (counter,))
            self.assertEqual(db.execute("SELECT subject FROM items WHERE item=?", (ITEM,)).fetchone(),
                             (owner.subject,) if owner else None)

    def test_logout_during_registration(self):
        ticket = self.cart.challenge(A)
        verify = app_attest._verify_registration
        async def verify_then_logout(*args):
            point = await verify(*args)
            self.cart.sessions.logout(A)
            return point
        with patch.object(app_attest, "_verify_registration", side_effect=verify_then_logout):
            self.assertFalse(self.register(A, ticket, self.attestation(ticket)))
        with self.assertRaises(PermissionError):
            self.cart.challenge(A)
        with self.cart._db() as db:
            self.assertEqual(db.execute("SELECT count(*) FROM devices").fetchone(), (0,))
            self.assertEqual(db.execute("SELECT used FROM tickets").fetchone(), (0,))

    def test_logout_during_assertion(self):
        op = self.prepare()
        verify = app_attest.Assertion.verify
        def verify_then_logout(proof):
            verify(proof)
            self.cart.sessions.logout(A)
        with patch.object(app_attest.Assertion, "verify", verify_then_logout):
            self.assertEqual(self.remove(op, self.sign(op)), "DENY")
        self.assertIsNone(self.cart.issue(A, self.kid, ITEM))
        self.assertIsNone(self.cart.committed(A, op))
        with self.assertRaises(PermissionError):
            self.cart.revoke(A, self.kid)
        self.check_state()
        with self.cart._db() as db:
            self.assertEqual(db.execute("SELECT used FROM tickets WHERE id=?", (op,)).fetchone(), (0,))
        other_op = self.cart.issue(OTHER, self.kid, ITEM)
        self.assertEqual(self.remove(other_op, self.sign(other_op), OTHER), "ALLOW")

    def test_session_expiry_blocks_fresh_ticket(self):
        self.now = 699
        op = self.prepare()
        self.now = 700
        self.assertEqual(self.remove(op, self.sign(op)), "DENY")
        self.assertIsNone(self.cart.committed(A, op))
        self.check_state()

    def test_rotation_preserves_device_but_not_pending_ticket(self):
        op = self.prepare()
        updated = self.cart.sessions.rotate(A, "replacement")
        self.assertEqual(self.remove(op, self.sign(op), A), "DENY")
        self.assertEqual(self.remove(op, self.sign(op), updated), "DENY")
        self.check_state()
        fresh = self.cart.issue(updated, self.kid, ITEM)
        self.assertEqual(self.remove(fresh, self.sign(fresh), updated), "ALLOW")
        self.cart.sessions.logout(A)
        self.assertIsNone(self.cart.committed(updated, fresh))

    def test_android_vector(self):
        self.assertEqual(_digest("a" * 32, ITEM).hex(),
                         "5ed6a9cc8e0bc694ee7b667dab8145bfed2fbabb17f2c506ba986da3020f6258")

    def test_real_anchor_rejects_synthetic_chain(self):
        ticket = self.cart.challenge(A)
        self.assertFalse(asyncio.run(self.cart.register(A, ticket, self.kid, self.attestation(ticket))))
        self.assertIsNone(self.cart.issue(A, self.kid, ITEM))

    def test_registration_constraints(self):
        ticket = self.cart.challenge(A)
        proof = self.attestation(ticket)
        for bad in [b"bad", bytes(65537), self.attestation(ticket, dev=True),
                    self.attestation("other"), self.attestation(ticket, app=APP + ".other")]:
            self.assertFalse(self.register(A, ticket, bad))
        self.assertFalse(self.register(OTHER, ticket, proof))
        self.assertTrue(self.register(A, ticket, proof))
        self.assertFalse(self.register(A, ticket, proof))
        ticket = self.cart.challenge(B)
        self.assertFalse(self.register(B, ticket, self.attestation(ticket)))
        self.assertIsNone(self.cart.issue(B, self.kid, b"other"))

    def test_signed_build_policy(self):
        ticket = self.cart.challenge(A)
        for options in [{"category": 2}, {"version": "41"}, {"category": None}, {"version": None}]:
            self.assertFalse(self.register(A, ticket, self.attestation(ticket, **options)))
        op = self.prepare()
        for options in [{"category": 2}, {"version": "41"}, {"category": None}, {"version": None}]:
            self.assertEqual(self.remove(op, self.sign(op, **options)), "DENY")
        self.check_state()

    def test_expired_registration(self):
        ticket = self.cart.challenge(A)
        self.now += 120
        self.assertFalse(self.register(A, ticket, self.attestation(ticket)))

    def test_wrong_proof_and_session(self):
        op = self.prepare()
        proof = self.sign(op)
        for bad in [b"bad", bytes(4097), self.sign(op, app=APP + ".other"), self.sign(op, SECOND),
                    self.sign(op, counter=0), self.sign("other"),
                    self.sign(op, key=ec.generate_private_key(ec.SECP256R1()))]:
            self.assertEqual(self.remove(op, bad), "DENY")
        self.assertEqual(self.remove(op, proof, B), "DENY")
        self.assertEqual(self.remove(op, proof, OTHER), "DENY")
        self.assertEqual(self.remove(op, proof, body=SECOND), "DENY")
        self.check_state()
        self.assertEqual(set(self.events), {"DENY"})

    def test_item_authorization_at_commit(self):
        op = self.prepare()
        self.assertIsNone(self.cart.issue(A, self.kid, b"other"))
        with self.cart._db(True) as db:
            db.execute("UPDATE items SET subject=? WHERE item=?", (B.subject, ITEM))
        self.assertEqual(self.remove(op, self.sign(op)), "DENY")
        self.check_state(owner=B)

    def test_expiry_and_revocation(self):
        op = self.prepare()
        self.now += 120
        self.assertEqual(self.remove(op, self.sign(op)), "DENY")
        op = self.cart.issue(A, self.kid, ITEM)
        self.cart.revoke(A, self.kid)
        self.assertIsNone(self.cart.issue(A, self.kid, ITEM))
        self.assertEqual(self.remove(op, self.sign(op)), "DENY")
        self.check_state()

    def test_fresh_operation_requires_higher_counter(self):
        op = self.prepare()
        proof = self.sign(op, counter=2)
        self.assertEqual(self.remove(op, proof), "ALLOW")
        self.assertEqual(self.remove(op, proof), "DENY")
        second = self.cart.issue(A, self.kid, SECOND)
        for n in [2, 1]:
            self.assertEqual(self.remove(second, self.sign(second, SECOND, n), body=SECOND), "DENY")
        self.check_state(2, None)
        self.assertEqual(self.remove(second, self.sign(second, SECOND, 3), body=SECOND), "ALLOW")
        self.check_state(3, None)

    def test_concurrent_submit(self):
        op = self.prepare()
        proof = self.sign(op)
        self.assertFalse(self.cart.committed(A, op))
        with ThreadPoolExecutor(max_workers=4) as pool:
            results = list(pool.map(lambda _: self.remove(op, proof), range(4)))
        self.assertTrue(self.cart.committed(A, op))
        self.assertIsNone(self.cart.committed(B, op))
        self.assertIsNone(self.cart.committed(OTHER, op))
        self.assertCountEqual(results, ["ALLOW", "DENY", "DENY", "DENY"])
        self.check_state(1, None)

    def test_rollback_and_observer(self):
        op = self.prepare()
        proof = self.sign(op)
        with self.cart._db(True) as db:
            db.execute("""CREATE TRIGGER stop BEFORE DELETE ON items
                          BEGIN SELECT RAISE(ABORT,'test'); END""")
        with self.assertRaises(sqlite3.IntegrityError):
            self.remove(op, proof)
        self.check_state()
        with self.cart._db(True) as db:
            db.execute("DROP TRIGGER stop")
        self.cart.observe = lambda _: 1 / 0
        self.assertEqual(self.remove(op, proof), "ALLOW")
        self.check_state(1, None)
