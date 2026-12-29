"""Local/CI verification for the standalone Android AAR and backend reference."""
import argparse
import hashlib
import io
import json
from pathlib import Path
import re
import subprocess
import sys
import xml.etree.ElementTree as ET
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

ROOT = Path(__file__).resolve().parents[1]


def run(*args):
    subprocess.run(args, cwd=ROOT, check=True)


def package_pilot(aar, digest, emulator):
    version, = re.findall(r"^librarySecurityVersion=([0-9A-Za-z.-]+)$",
                          (ROOT / "gradle.properties").read_text(), re.MULTILINE)
    modules = (ROOT / "security/build/reports/runtime-modules.txt").read_text().splitlines()
    if not modules or not all(module.count(":") == 2 for module in modules):
        raise ValueError("Missing resolved runtime modules")
    entries = {
        aar.name: aar.read_bytes(),
        "README.md": (ROOT / "docs/release-pilot.md").read_bytes(),
    }
    if hashlib.sha256(entries[aar.name]).hexdigest() != digest:
        raise RuntimeError("AAR changed before packaging")
    for name in ("integrations/play/PlayTokenProvider.kt", "integrations/backend/cart.py",
                 "integrations/backend/play.py", "integrations/backend/test_cart.py",
                 "integrations/backend/session_registry.py", "integrations/backend/test_session_registry.py",
                 "tools/evaluate_pilot.py", "docs/pilot-integrity.md"):
        entries[name] = (ROOT / name).read_bytes()
    adapter, = re.findall(r"com.google.android.play:integrity:[0-9.]+",
                          (ROOT / "tools/consumer/build.gradle").read_text())
    manifest = {
        "version": version, "channel": "internal-pilot", "aar_sha256": digest,
        "core_runtime_modules": modules, "optional_adapter": adapter,
        "verified": ["unit", "lint", "backend-fixtures", "release-xml", "r8-consumer-build"]
                    + (["emulator-consumer"] if emulator else []),
        "live_play_verified": False,
    }
    entries["release.json"] = (json.dumps(manifest, indent=2) + "\n").encode()
    entries["SHA256SUMS"] = "".join(
        f"{hashlib.sha256(data).hexdigest()}  {name}\n" for name, data in sorted(entries.items())
    ).encode()
    bundle = aar.with_name(f"LibrarySecurity-{version}.zip")
    staging = bundle.with_suffix(".zip.tmp")
    with ZipFile(staging, "w") as out:
        for name, data in sorted(entries.items()):
            out.writestr(ZipInfo(name), data, compress_type=ZIP_DEFLATED)
    staging.replace(bundle)
    bundle.with_suffix(".zip.sha256").write_text(
        f"{hashlib.sha256(bundle.read_bytes()).hexdigest()}  {bundle.name}\n", encoding="ascii"
    )
    print("Packaged", bundle.name)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--offline", action="store_true")
    parser.add_argument("--bundle", action="store_true",
                        help="Include Play consumer compilation and assemble a local pilot ZIP")
    parser.add_argument("--consumer", action="store_true", help="Compile an R8 release fixture")
    parser.add_argument("--play", action="store_true", help="Compile the fixture with Play adapter")
    parser.add_argument("--emulator", help="Also run the consumer on the named test emulator")
    args = parser.parse_args()
    checksum = ROOT / "dist/LibrarySecurity.aar.sha256"
    checksum.unlink(missing_ok=True)
    flags = ["--offline"] if args.offline else []
    run(ROOT / "gradlew", *flags, ":security:check", ":security:lintRelease",
        ":security:exportAar", ":security:runtimeInventory")
    for folder in ("tools", "integrations/backend"):
        run(sys.executable, "-m", "unittest", "discover", "-s", folder)
    aar = ROOT / "dist/LibrarySecurity.aar"
    digest = hashlib.sha256(aar.read_bytes()).hexdigest()
    with ZipFile(aar) as archive:
        manifest = ET.fromstring(archive.read("AndroidManifest.xml"))
        if any(entry.tag != "uses-sdk" for entry in manifest):
            raise ValueError("Unexpected manifest entries in core SDK")
        with ZipFile(io.BytesIO(archive.read("classes.jar"))) as jar:
            names = jar.namelist()
            for api in ("AndroidRasp", "IntegrityAction", "WebViewPolicy", "SensitiveUi",
                        "RaspMonitor", "RaspMetrics"):
                if f"dev/librarysecurity/{api}.class" not in names:
                    raise ValueError(f"Missing public API {api}")
            if any("Test.class" in name or "PlayTokenProvider" in name for name in names):
                raise ValueError("Test classes or Play adapter packaged into core")
    if args.consumer or args.play or args.emulator or args.bundle:
        options = ["--play"] if args.play or args.bundle else []
        if args.emulator:
            options += ["--emulator", args.emulator]
        run(sys.executable, "tools/verify_consumer.py", *flags, *options)
    if hashlib.sha256(aar.read_bytes()).hexdigest() != digest:
        raise RuntimeError("Artifact changed during verification")
    if args.bundle:
        package_pilot(aar, digest, args.emulator)
    checksum.write_text(f"{digest}  {aar.name}\n", encoding="ascii")
    print("Verified", aar.name, digest)


if __name__ == "__main__":
    main()
