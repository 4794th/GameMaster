// swift-tools-version:5.9
import PackageDescription

// GameMasterCore: everything testable (events, arguments, runner, errors, bootstrap). GameMasterApp: the SwiftUI shell.
let package = Package(
    name: "GameMaster",
    platforms: [.macOS(.v13)],
    products: [
        .executable(name: "GameMaster", targets: ["GameMasterApp"]),
    ],
    targets: [
        .target(name: "GameMasterCore"),
        .executableTarget(name: "GameMasterApp", dependencies: ["GameMasterCore"]),
        .testTarget(name: "GameMasterCoreTests", dependencies: ["GameMasterCore"]),
    ]
)
