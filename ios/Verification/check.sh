#!/bin/sh
# Checks public API separately from internal synthetic tests.
set -eu
cd "$(dirname "$0")/.."
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
target="$(uname -m)-apple-macosx12.0"
swiftc -target "$target" -enable-testing -emit-library -emit-module -module-name LibrarySecurity \
  Sources/LibrarySecurity/*.swift -emit-module-path "$work/LibrarySecurity.swiftmodule" \
  -o "$work/libLibrarySecurity.dylib"
swiftc -target "$target" -I "$work" -typecheck Verification/Consumer.swift
swiftc -target "$target" -I "$work" -L "$work" -lLibrarySecurity \
  -Xlinker -rpath -Xlinker "$work" Tests/LibrarySecurityTests/Scenarios.swift \
  Verification/RunScenarios.swift -o "$work/scenarios"
"$work/scenarios"
