"""Build an isolated release consumer. Only install when a test emulator is explicitly selected."""
import argparse
import hashlib
import os
from pathlib import Path
import re
import secrets
import shutil
import subprocess
import sys
import tempfile
import time

ROOT = Path(__file__).resolve().parents[1]
FIXTURE = ROOT / "tools/consumer"
PACKAGE = "org.example.raspsmoke"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--emulator", help="Dedicated emulator serial, e.g. emulator-5554")
    parser.add_argument("--play", action="store_true", help="Also compile the optional Play adapter")
    parser.add_argument("--offline", action="store_true")
    args = parser.parse_args()
    if args.emulator and not re.fullmatch(r"emulator-\d+", args.emulator):
        parser.error("Only an emulator serial is accepted")
    sdk = Path(os.environ["ANDROID_HOME"])
    adb = [sdk / "platform-tools/adb", "-s", args.emulator]
    aar = ROOT / "dist/LibrarySecurity.aar"
    print("Testing AAR SHA-256", hashlib.sha256(aar.read_bytes()).hexdigest(), flush=True)
    with tempfile.TemporaryDirectory(prefix="rasp-consumer-") as directory:
        tmp = Path(directory)
        src = tmp / "src/main"
        java = src / "java"
        java.mkdir(parents=True)
        xml = src / "res/xml/network_security_config.xml"
        xml.parent.mkdir(parents=True)
        shutil.copy(ROOT / "examples/release/res/xml" / xml.name, xml)
        shutil.copy(FIXTURE / "AndroidManifest.xml", src)
        shutil.copy(FIXTURE / "build.gradle", tmp)
        shutil.copy(ROOT / "gradle.properties", tmp)
        shutil.copy(aar, tmp)
        (tmp / "settings.gradle").write_text("rootProject.name = 'AarConsumer'\n")
        if args.play:
            shutil.copy(ROOT / "integrations/play/PlayTokenProvider.kt", java)

        def run(*cmd):
            subprocess.run(cmd, cwd=tmp, check=True)

        (tmp / "password").write_text(secrets.token_hex(24) + "\n")
        key = ["-alias", "fixture", "-keystore", "fixture.p12", "-storepass:file", "password"]
        run("keytool", "-genkeypair", *key, "-keypass:file", "password", "-keyalg", "RSA",
            "-keysize", "2048", "-validity", "1", "-dname", "CN=Test")
        cert = subprocess.check_output(["keytool", "-exportcert", *key], cwd=tmp)
        marker = secrets.token_hex(12)
        source = (FIXTURE / "SmokeActivity.kt").read_text()
        (java / "SmokeActivity.kt").write_text(
            source.replace("FIXTURE_CERT", hashlib.sha256(cert).hexdigest()).replace("FIXTURE_RUN", marker)
        )
        flags = (["-PwithPlay"] if args.play else []) + (["--offline"] if args.offline else [])
        run(ROOT / "gradlew", "--max-workers=2", "assembleRelease", *flags)
        merged = tmp / "build/intermediates/merged_manifests/release/AndroidManifest.xml"
        run(sys.executable, ROOT / "tools/check_release.py", "--manifest", merged,
            "--network-config", xml, "--allow-exported", PACKAGE + ".SmokeActivity")
        signer = sdk / "build-tools/34.0.0/apksigner"
        apk, = (tmp / "build/outputs/apk/release").glob("*-unsigned.apk")
        run(signer, "sign", "--ks", "fixture.p12", "--ks-pass", "file:password",
            "--out", "consumer.apk", apk)
        run(signer, "verify", "consumer.apk")
        if not args.emulator:
            return
        for _ in range(90):
            booted = subprocess.check_output([*adb, "shell", "getprop", "sys.boot_completed"])
            if booted.strip() == b"1":
                break
            time.sleep(2)
        else:
            raise TimeoutError("Emulator did not finish booting")
        if subprocess.check_output([*adb, "shell", "pm", "list", "packages", PACKAGE]).strip():
            raise RuntimeError("Use an isolated emulator without the test package")
        run(*adb, "install", "--no-incremental", "consumer.apk")
        try:
            started = subprocess.check_output(
                [*adb, "shell", "am", "start", "-W", "-n", PACKAGE + "/.SmokeActivity"],
                stderr=subprocess.STDOUT, timeout=60,
            )
            if b"Status: ok" not in started:
                raise RuntimeError("Failed to launch the test activity")
            for _ in range(30):
                output = subprocess.check_output([*adb, "logcat", "-d", "-s", "RaspSmoke:I"])
                if (marker + " passed").encode() in output:
                    print("Release consumer passed on", args.emulator)
                    return
                time.sleep(1)
            raise RuntimeError("No success marker from the release consumer")
        finally:
            run(*adb, "uninstall", PACKAGE)


if __name__ == "__main__":
    main()
