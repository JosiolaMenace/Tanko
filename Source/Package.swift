// swift-tools-version:5.9
import PackageDescription

let package = Package(
    name: "Tanko",
    platforms: [.macOS(.v14)],
    targets: [
        .systemLibrary(name: "CArchive"),
        .target(name: "TankoCore", dependencies: ["CArchive"], swiftSettings: [.enableUpcomingFeature("BareSlashRegexLiterals")]),
        .executableTarget(name: "Tanko", dependencies: ["TankoCore"]),
        .executableTarget(name: "TankoCheck", dependencies: ["TankoCore"]),
    ]
)
