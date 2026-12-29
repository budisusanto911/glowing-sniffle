// swift-tools-version: 5.7
import PackageDescription

let package = Package(
    name: "LibrarySecurity",
    platforms: [.iOS(.v15), .macOS(.v12)],
    products: [.library(name: "LibrarySecurity", targets: ["LibrarySecurity"])],
    targets: [
        .target(name: "LibrarySecurity"),
        .testTarget(name: "LibrarySecurityTests", dependencies: ["LibrarySecurity"])
    ]
)
