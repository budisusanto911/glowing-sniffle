import base64
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
import json
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
import threading
import unittest
from unittest.mock import Mock, patch

from cart import CartService, Decision, Session, initialize
from play import AccessMode, AccessRisk, PlayVerifier, google_decode, request_hash


class CartTest(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.db = Path(directory.name) / "cart.db"
        initialize(self.db)
        self.execute("INSERT INTO items VALUES ('item-42', 'alice')")
        self.alice = Session("alice", "session-a")
        self.bob = Session("bob", "session-b")
        self.time = 1000000
        self.app = "org.example.shop"
        self.cert = "12" * 32
        self.decode = Mock()
        self.policy = PlayVerifier(self.app, frozenset([self.cert]), 4, self.decode)
        self.service = CartService(self.db, self.policy, lambda: self.time)
        for session in (self.alice, self.bob, Session("alice", "other-session")):
            self.service.sessions.start(session, expires_at=1600)
        self.body = b"item-42"
        self.op = self.service.issue(self.alice, self.body)
        self.payload = {
            "requestDetails": {"requestHash": request_hash(self.op, self.body),
                               "timestampMillis": str(self.time), "requestPackageName": self.app},
            "appIntegrity": {"packageName": self.app, "versionCode": "4",
                             "certificateSha256Digest": [
                                 base64.urlsafe_b64encode(bytes.fromhex(self.cert)).decode().rstrip("=")
                             ], "appRecognitionVerdict": "PLAY_RECOGNIZED"},
            "deviceIntegrity": {"deviceRecognitionVerdict": ["MEETS_DEVICE_INTEGRITY"]},
            "accountDetails": {"appLicensingVerdict": "LICENSED"},
        }
        self.decode.return_value = {"tokenPayloadExternal": self.payload}

    def execute(self, sql):
        db = sqlite3.connect(self.db)
        try:
            with db:
                return db.execute(sql).fetchall()
        finally:
            db.close()

    def submit(self, session=None, body=None, token="fixture"):
        return self.service.submit(session or self.alice, self.op, body or self.body, token)

    def assert_unchanged(self):
        self.assertEqual([("item-42", "alice")], self.execute("SELECT * FROM items"))
        self.assertFalse(self.service.applied(self.alice, self.op))

    def test_logout_during_decode(self):
        def logout(*args):
            self.service.sessions.logout(self.alice)
            return self.decode.return_value
        self.decode.side_effect = logout
        self.assertEqual(Decision.DENY, self.submit())
        self.decode.assert_called_once()
        self.assert_unchanged()
        self.assertEqual([(0,)], self.execute("SELECT applied FROM operations"))
        self.assertEqual(Decision.DENY, self.submit())
        self.decode.assert_called_once()
        with self.assertRaises(PermissionError):
            self.service.issue(self.alice, self.body)

    def test_session_expires_while_operation_is_still_fresh(self):
        self.time = 1599000
        self.op = self.service.issue(self.alice, self.body)
        self.payload["requestDetails"].update(requestHash=request_hash(self.op, self.body),
                                              timestampMillis=str(self.time))
        def expire(*args):
            self.time = 1600000
            return self.decode.return_value
        self.decode.side_effect = expire
        self.assertEqual(Decision.DENY, self.submit())
        self.decode.assert_called_once()
        self.assert_unchanged()

    def test_logout_hides_result_but_does_not_reverse_commit(self):
        self.assertEqual(Decision.ALLOW, self.submit())
        self.service.sessions.logout(self.alice)
        self.assertFalse(self.service.applied(self.alice, self.op))
        self.assertEqual([(1,)], self.execute("SELECT applied FROM operations"))
        self.assertEqual([], self.execute("SELECT * FROM items"))

    def test_rotated_session_requires_new_operation(self):
        updated = self.service.sessions.rotate(self.alice, "rotated")
        self.assertEqual(Decision.DENY, self.submit())
        self.assertEqual(Decision.DENY, self.submit(updated))
        self.decode.assert_not_called()
        self.op = self.service.issue(updated, self.body)
        self.payload["requestDetails"]["requestHash"] = request_hash(self.op, self.body)
        self.assertEqual(Decision.ALLOW, self.submit(updated))

    def test_android_vector(self):
        self.assertEqual("5ed6a9cc8e0bc694ee7b667dab8145bfed2fbabb17f2c506ba986da3020f6258",
                         request_hash("a"*32, self.body))

    def test_owner_success_and_repeated_request(self):
        self.assertEqual(Decision.ALLOW, self.submit())
        self.assertEqual([], self.execute("SELECT * FROM items"))
        self.assertEqual(Decision.DENY, self.submit())
        self.assertTrue(self.service.applied(self.alice, self.op))
        self.assertFalse(self.service.applied(self.bob, self.op))
        self.decode.assert_called_once()

    def test_wrong_owner_session_or_object(self):
        with self.assertRaises(PermissionError):
            self.service.issue(self.bob, self.body)
        self.assertEqual(Decision.DENY, self.submit(self.bob))
        self.assertEqual(Decision.DENY, self.submit(Session("alice", "other-session")))
        self.assertEqual(Decision.DENY, self.submit(body=b"item-43"))
        self.assertEqual(Decision.DENY, self.submit(token=""))
        self.decode.assert_not_called()
        self.assert_unchanged()

    def test_concurrent_submissions_commit_once(self):
        barrier = threading.Barrier(2)
        def wait_for_other(*args):
            barrier.wait(timeout=4)
            return self.decode.return_value
        self.decode.side_effect = wait_for_other
        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(lambda _: self.submit(), range(2)))
        self.assertCountEqual([Decision.ALLOW, Decision.DENY], results)
        self.assertEqual([], self.execute("SELECT * FROM items"))

    def test_ownership_must_still_hold_at_commit(self):
        def transfer(*args):
            self.execute("UPDATE items SET owner='bob'")
            return self.decode.return_value
        self.decode.side_effect = transfer
        self.assertEqual(Decision.DENY, self.submit())
        self.assertEqual([("item-42", "bob")], self.execute("SELECT * FROM items"))
        self.assertFalse(self.service.applied(self.alice, self.op))

    def test_invalid_proof_or_different_action(self):
        for section, key, invalid in [
            ("requestDetails", "requestHash", "other"),
            ("requestDetails", "requestPackageName", "other"),
            ("requestDetails", "timestampMillis", "100"),
            ("requestDetails", "timestampMillis", "999999999"),
            ("appIntegrity", "packageName", "other"),
            ("appIntegrity", "appRecognitionVerdict", "UNEVALUATED"),
            ("appIntegrity", "versionCode", "3"),
            ("appIntegrity", "certificateSha256Digest", ["invalid"]),
            ("accountDetails", "appLicensingVerdict", "UNLICENSED"),
        ]:
            with self.subTest(key=key), patch.dict(self.payload[section], {key: invalid}):
                self.assertEqual(Decision.DENY, self.submit())
        self.assert_unchanged()

    def test_unavailable_device_verdict(self):
        self.payload["deviceIntegrity"] = {}
        self.assertEqual(Decision.STEP_UP, self.submit())
        self.assert_unchanged()

    def access(self, labels):
        self.payload["environmentDetails"] = {"appAccessRiskVerdict": {"appsDetected": labels}}

    def test_active_signals_require_step_up_without_cart_mutation(self):
        events = []
        self.service.verifier = replace(self.policy, access_mode=AccessMode.REQUIRE,
                                        observe_access=events.append)
        for source in ("KNOWN", "UNKNOWN"):
            for label in ("CAPTURING", "CONTROLLING", "OVERLAYS"):
                self.access(["KNOWN_INSTALLED", f"{source}_{label}"])
                self.assertEqual(Decision.STEP_UP, self.submit())
                self.assert_unchanged()
        self.assertEqual([AccessRisk.ACTIVE_SIGNAL] * 6, events)

    def test_required_signal_unavailable_or_malformed(self):
        self.service.verifier = replace(self.policy, access_mode=AccessMode.REQUIRE)
        self.assertEqual(Decision.STEP_UP, self.submit())
        for value in (None, [], "KNOWN_INSTALLED", ["FUTURE_LABEL"], [None, "KNOWN_INSTALLED"]):
            self.access(value)
            self.assertEqual(Decision.STEP_UP, self.submit())
        self.assert_unchanged()

    def test_installation_alone_is_neutral(self):
        self.service.verifier = replace(self.policy, access_mode=AccessMode.REQUIRE)
        self.access(["UNKNOWN_INSTALLED", "KNOWN_INSTALLED"])
        self.assertEqual(Decision.ALLOW, self.submit())

    def test_observe_only_emits_enum(self):
        events = []
        self.service.verifier = replace(self.policy, observe_access=events.append)
        self.access(["KNOWN_OVERLAYS"])
        self.assertEqual(Decision.ALLOW, self.submit())
        self.assertEqual([AccessRisk.ACTIVE_SIGNAL], events)

    def test_policy_rollback_preserves_baseline_and_ownership(self):
        self.access(["UNKNOWN_CAPTURING"])
        self.service.verifier = replace(self.policy, access_mode=AccessMode.REQUIRE,
                                        observe_access=Mock(side_effect=TimeoutError()))
        self.assertEqual(Decision.STEP_UP, self.submit())
        self.service.verifier = replace(self.service.verifier, access_mode=AccessMode.OBSERVE)
        self.assertEqual(Decision.DENY, self.submit(self.bob))
        with patch.dict(self.payload, {"deviceIntegrity": {}}):
            self.assertEqual(Decision.STEP_UP, self.submit())
        with patch.dict(self.payload["requestDetails"], {"requestHash": "other"}):
            self.assertEqual(Decision.DENY, self.submit())
        self.assert_unchanged()
        self.assertEqual(Decision.ALLOW, self.submit())

    def test_invalid_configuration_cannot_disable_enforcement(self):
        with self.assertRaises(ValueError):
            replace(self.policy, access_mode="require")

    def test_rejects_fractional_and_boolean_numeric_claims(self):
        for section, key in (("requestDetails", "timestampMillis"), ("appIntegrity", "versionCode")):
            for value in (True, self.time + 0.5, " 1000000", "1_000_000"):
                with patch.dict(self.payload[section], {key: value}):
                    self.assertEqual(Decision.DENY, self.submit())
        self.assert_unchanged()

    def test_decoder_timeout_or_malformed_proof(self):
        self.decode.side_effect = TimeoutError()
        self.assertEqual(Decision.RETRY_LATER, self.submit())
        self.decode.side_effect = None
        self.decode.return_value = {}
        self.assertEqual(Decision.DENY, self.submit())
        self.assert_unchanged()

    def test_expired_operation(self):
        self.time += 121000
        self.assertEqual(Decision.DENY, self.submit())
        self.decode.assert_not_called()
        self.assert_unchanged()

    def test_expiry_while_decoder_runs(self):
        def delay(*args):
            self.time += 120000
            return self.decode.return_value
        self.decode.side_effect = delay
        self.assertEqual(Decision.DENY, self.submit())
        self.assert_unchanged()

    def test_opt_in_observer_only_receives_decision(self):
        events = []
        self.service.observe = events.append
        self.assertEqual(Decision.DENY, self.submit(self.bob))
        self.assertEqual(Decision.ALLOW, self.submit())
        self.assertEqual([Decision.DENY, Decision.ALLOW], events)

    def test_observer_outage_does_not_affect_decision(self):
        self.service.observe = Mock(side_effect=TimeoutError())
        self.assertEqual(Decision.DENY, self.submit(self.bob))
        self.assertEqual(Decision.ALLOW, self.submit())
        self.assertTrue(self.service.applied(self.alice, self.op))

    @patch("play.HTTPSConnection")
    def test_google_decoder_http_contract(self, connection):
        client = connection.return_value
        response = client.getresponse.return_value
        response.status = 200
        response.read.return_value = json.dumps(self.decode.return_value).encode()
        decoded = google_decode(self.app, "fixture", "test-credential")
        self.assertEqual(self.decode.return_value, decoded)
        self.assertEqual(("POST", "/v1/org.example.shop:decodeIntegrityToken"),
                         client.request.call_args.args[:2])
        client.close.assert_called_once()
