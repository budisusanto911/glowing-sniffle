"""Backend-only Play verification for the cart pilot. No credentials live in the SDK."""
import base64
from dataclasses import dataclass
from enum import Enum
from hashlib import sha256
from http.client import HTTPSConnection, HTTPException
import json
import re
from typing import Callable


class Decision(str, Enum):
    ALLOW = "ALLOW"
    DENY = "DENY"
    STEP_UP = "STEP_UP"
    RETRY_LATER = "RETRY_LATER"


class AccessMode(Enum):
    OBSERVE = "observe"
    REQUIRE = "require"


class AccessRisk(Enum):
    NO_ACTIVE_SIGNAL = "no_active_signal"
    ACTIVE_SIGNAL = "active_signal"
    UNAVAILABLE = "unavailable"


_ACTIVE = frozenset(
    f"{source}_{signal}" for source in ("KNOWN", "UNKNOWN")
    for signal in ("CAPTURING", "CONTROLLING", "OVERLAYS")
)


def access_risk(payload: dict) -> AccessRisk:
    """Classify only Google-decoded app access signals. Installation alone is neutral."""
    environment = payload.get("environmentDetails")
    verdict = environment.get("appAccessRiskVerdict") if isinstance(environment, dict) else None
    labels = verdict.get("appsDetected") if isinstance(verdict, dict) else None
    if not isinstance(labels, list) or not labels or not all(isinstance(x, str) for x in labels):
        return AccessRisk.UNAVAILABLE
    if _ACTIVE.intersection(labels):
        return AccessRisk.ACTIVE_SIGNAL
    if set(labels) <= {"KNOWN_INSTALLED", "UNKNOWN_INSTALLED"}:
        return AccessRisk.NO_ACTIVE_SIGNAL
    return AccessRisk.UNAVAILABLE


def decimal_claim(value) -> int:
    # Reject booleans, fractional JSON numbers and ambiguous numeric strings.
    if type(value) not in (str, int) or not re.fullmatch(r"[0-9]{1,19}", str(value)):
        raise ValueError("Malformed integer claim")
    return int(value)


def request_hash(operation: str, body: bytes) -> str:
    prefix = f"librarysecurity-v1\ncart.remove\n{operation}\n".encode("ascii")
    return sha256(prefix + body).hexdigest()


def google_decode(package: str, token: str, access_token: str) -> dict:
    """Use a fresh service access token from the backend's credential provider."""
    if not re.fullmatch(r"[A-Za-z0-9_.]+", package) or not access_token:
        raise ValueError("Invalid backend configuration")
    client = HTTPSConnection("playintegrity.googleapis.com", timeout=8)
    try:
        client.request(
            "POST", f"/v1/{package}:decodeIntegrityToken",
            body=json.dumps({"integrity_token": token}).encode(),
            headers={"Authorization": "Bearer " + access_token, "Content-Type": "application/json"},
        )
        response = client.getresponse()
        if response.status == 400:
            return {}
        if response.status != 200:
            raise OSError("Decoder unavailable")
        return json.loads(response.read(65537))
    finally:
        client.close()


@dataclass(frozen=True)
class PlayVerifier:
    package: str
    signer_hex: frozenset[str]
    minimum_version: int
    decode: Callable[[str, str], dict]
    access_mode: AccessMode = AccessMode.OBSERVE
    observe_access: Callable[[AccessRisk], None] | None = None

    def __post_init__(self):
        if not isinstance(self.access_mode, AccessMode):
            raise ValueError("Invalid app access policy")
        if not self.signer_hex or not all(re.fullmatch(r"[A-Fa-f0-9]{64}", s) for s in self.signer_hex):
            raise ValueError("Expected a nonempty set of certificate SHA-256 fingerprints")
        if not re.fullmatch(r"[A-Za-z0-9_.]+", self.package) or self.minimum_version < 1:
            raise ValueError("Invalid app identity")

    def verify(self, token: str, expected_hash: str, issued: int, now: int) -> Decision:
        if not isinstance(token, str) or not token.strip() or len(token) > 65536:
            return Decision.DENY
        try:
            # Only consume the decoder's server-side result. Never accept claims from a client.
            payload = self.decode(self.package, token)["tokenPayloadExternal"]
            request = payload["requestDetails"]
            timestamp = decimal_claim(request["timestampMillis"])
            if (request["requestPackageName"] != self.package or request["requestHash"] != expected_hash
                    or timestamp < issued - 5000 or timestamp > now + 5000 or now - timestamp > 120000):
                return Decision.DENY
            app = payload["appIntegrity"]
            if (app["appRecognitionVerdict"] != "PLAY_RECOGNIZED" or app["packageName"] != self.package
                    or decimal_claim(app["versionCode"]) < self.minimum_version
                    or payload["accountDetails"]["appLicensingVerdict"] != "LICENSED"):
                return Decision.DENY
            expected = {bytes.fromhex(s) for s in self.signer_hex}
            certs = app["certificateSha256Digest"]
            if not isinstance(certs, list) or len(certs) != len(expected):
                return Decision.DENY
            actual = {base64.b64decode(s + "=" * (-len(s) % 4), altchars=b"-_", validate=True)
                      for s in certs}
            if actual != expected:
                return Decision.DENY
            signals = payload.get("deviceIntegrity", {}).get("deviceRecognitionVerdict", [])
            if (not isinstance(signals, list) or not all(isinstance(s, str) for s in signals)
                    or "MEETS_DEVICE_INTEGRITY" not in signals):
                return Decision.STEP_UP
            # This extra policy can only restrict a request that passed all baseline checks.
            risk = access_risk(payload)
            if self.observe_access is not None:
                try:
                    self.observe_access(risk)
                except Exception:
                    pass
            if self.access_mode is AccessMode.REQUIRE and risk is not AccessRisk.NO_ACTIVE_SIGNAL:
                return Decision.STEP_UP
            return Decision.ALLOW
        except (HTTPException, OSError):
            return Decision.RETRY_LATER
        except (KeyError, TypeError, ValueError, OverflowError, AttributeError):
            return Decision.DENY
