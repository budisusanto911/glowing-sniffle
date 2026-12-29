"""Check decoded Android release XML against this project's conservative baseline."""

import argparse
from pathlib import Path
import sys
import xml.etree.ElementTree as ET

ANDROID = "{http://schemas.android.com/apk/res/android}"
COMPONENTS = {"activity", "activity-alias", "service", "provider", "receiver"}


def qualified_name(package: str, name: str) -> str:
    if name.startswith("."):
        return package + name
    if "." not in name:
        return package + "." + name
    return name


def check_release(
    manifest: ET.Element, network_file: Path, allowed: set[str]
) -> list[str]:
    apps = manifest.findall("application")
    package = manifest.get("package")
    if manifest.tag != "manifest" or len(apps) != 1 or not package:
        raise ValueError("Expected a merged app manifest with package and one application")
    app = apps[0]
    errors = []

    for key in ("debuggable", "testOnly", "usesCleartextTraffic"):
        if app.get(ANDROID + key, "false") != "false":
            errors.append(f"Release application must omit {key} or set it to false")

    for component in app:
        if component.tag not in COMPONENTS:
            continue
        name = component.get(ANDROID + "name", "")
        if not name or "${" in name or name.startswith(("@", "?")):
            errors.append(f"Unresolved {component.tag} name")
            continue
        full = qualified_name(package, name)
        if full.rsplit(".", 1)[-1] == "MoEDebuggerActivity":
            errors.append(f"Remove debug activity from release: {full}")
        exported = component.get(ANDROID + "exported")
        if exported not in ("true", "false"):
            errors.append(f"Set android:exported explicitly: {full}")
        elif exported == "true" and full not in allowed:
            errors.append(f"Unreviewed exported {component.tag}: {full}")

    reference = app.get(ANDROID + "networkSecurityConfig")
    if network_file.suffix != ".xml" or reference != "@xml/" + network_file.stem:
        raise ValueError("networkSecurityConfig must reference the supplied XML by name")
    config = ET.parse(network_file).getroot()
    if config.tag != "network-security-config":
        raise ValueError("Invalid network security configuration root")
    base = config.findall("base-config")
    if len(base) != 1 or base[0].get("cleartextTrafficPermitted") != "false":
        errors.append("Require one base-config with cleartextTrafficPermitted=false")
    for domain in config.iter("domain-config"):
        if domain.get("cleartextTrafficPermitted", "false") != "false":
            errors.append("Remove cleartext exception from release domain-config")
    return errors


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument("--network-config", type=Path, required=True)
    parser.add_argument("--allow-exported", action="append", default=[], metavar="FULL_CLASS_NAME")
    args = parser.parse_args()
    try:
        errors = check_release(
            ET.parse(args.manifest).getroot(), args.network_config, set(args.allow_exported)
        )
    except (OSError, ValueError, ET.ParseError, LookupError) as error:
        print(f"Cannot check release XML: {error}", file=sys.stderr)
        return 2
    for error in errors:
        print(error, file=sys.stderr)
    if errors:
        return 1
    print("Supplied manifest and network XML pass the release baseline.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
