from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
import xml.etree.ElementTree as ET

from check_release import ANDROID, check_release


class ReleaseTest(unittest.TestCase):
    def setUp(self):
        sample = Path(__file__).resolve().parents[1] / "examples/release"
        self.root = ET.parse(sample / "AndroidManifest.xml").getroot()
        self.app = self.root.find("application")
        self.network = sample / "res/xml/network_security_config.xml"
        self.allowed = {"org.example.shop.MainActivity"}

    def check(self):
        return check_release(self.root, self.network, self.allowed)

    def test_reviewed_launcher_passes(self):
        self.assertEqual([], self.check())

    def test_allowlist_compares_full_names(self):
        self.allowed = {"MainActivity", "other.MainActivity", "*"}
        self.assertEqual(1, len(self.check()))

    def test_exported_components_and_implicit_visibility(self):
        for tag in ("activity", "activity-alias", "provider", "receiver", "service"):
            with self.subTest(tag=tag):
                component = ET.SubElement(self.app, tag, {ANDROID + "name": "Internal"})
                self.assertEqual(1, len(self.check()))
                component.set(ANDROID + "exported", "true")
                self.assertEqual(1, len(self.check()))
                component.set(ANDROID + "exported", "false")
                self.assertEqual([], self.check())

    def test_debug_activity_cannot_be_allowlisted(self):
        name = "org.example.sdk.MoEDebuggerActivity"
        self.allowed.add(name)
        ET.SubElement(self.app, "activity", {ANDROID + "name": name, ANDROID + "exported": "true"})
        self.assertEqual(1, len(self.check()))

    def test_build_flags(self):
        for flag in ("debuggable", "testOnly", "usesCleartextTraffic"):
            self.app.set(ANDROID + flag, "true")
        self.assertEqual(3, len(self.check()))

    def test_mismatched_network_resource_is_an_error(self):
        self.app.set(ANDROID + "networkSecurityConfig", "@xml/other")
        with self.assertRaises(ValueError):
            self.check()

    def test_cleartext_must_be_denied_even_for_nested_domains(self):
        with TemporaryDirectory() as tmp:
            self.network = Path(tmp) / self.network.name
            for body in (
                "",
                '<base-config cleartextTrafficPermitted="true"/>',
                '<base-config cleartextTrafficPermitted="false"/><domain-config>'
                '<domain-config cleartextTrafficPermitted="true"/></domain-config>',
            ):
                self.network.write_text(f"<network-security-config>{body}</network-security-config>")
                self.assertEqual(1, len(self.check()))
