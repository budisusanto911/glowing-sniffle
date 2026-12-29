"""Build the local Swift source package from an explicit list of public files."""
from hashlib import sha256
from pathlib import Path
from zipfile import ZipFile, ZipInfo, ZIP_DEFLATED

ROOT = Path(__file__).resolve().parents[1]
PACKAGE = ROOT / "ios"
FILES = (
    "Package.swift", "README.md",
    "Sources/LibrarySecurity/AppAttestClient.swift",
    "Sources/LibrarySecurity/IntegrityAction.swift",
    "Sources/LibrarySecurity/KeychainStore.swift",
    "Tests/LibrarySecurityTests/LibrarySecurityTests.swift",
    "Tests/LibrarySecurityTests/Scenarios.swift",
    "Verification/Consumer.swift", "Verification/check.sh", "Verification/RunScenarios.swift",
    "Backend/app_attest.py", "Backend/test_app_attest.py",
    "Backend/session_registry.py", "Backend/test_session_registry.py",
    "Backend/requirements.in", "Backend/requirements.txt",
)


def build():
    path = ROOT / "dist/LibrarySecurity-iOS-0.1.0-pilot.2.zip"
    path.parent.mkdir(exist_ok=True)
    files = {}
    for name in FILES:
        file = PACKAGE / name
        expected = file
        if name in ("Backend/session_registry.py", "Backend/test_session_registry.py"):
            # Materialize the two shared modules, never arbitrary symlinks.
            expected = ROOT / "integrations/backend" / file.name
        if file.resolve() != expected or not file.is_file():
            raise ValueError(name)
        files[name] = file.read_bytes()
    files["SHA256SUMS"] = "".join(f"{sha256(data).hexdigest()}  {name}\n"
                                  for name, data in files.items()).encode()
    with ZipFile(path, "w") as archive:
        for name, data in files.items():
            entry = ZipInfo("LibrarySecurity/" + name)
            entry.create_system = 3
            entry.external_attr = (0o100755 if name.endswith(".sh") else 0o100644) << 16
            archive.writestr(entry, data, compress_type=ZIP_DEFLATED)
    with ZipFile(path) as archive:
        assert archive.testzip() is None
        assert {name.removeprefix("LibrarySecurity/"): archive.read(name)
                for name in archive.namelist()} == files
    checksum = f"{sha256(path.read_bytes()).hexdigest()}  {path.name}\n"
    path.with_suffix(".zip.sha256").write_text(checksum)
    print(checksum, end="")


if __name__ == "__main__":
    build()
