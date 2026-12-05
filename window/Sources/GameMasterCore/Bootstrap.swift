import Foundation

/// One program to run while preparing the app's own Python environment.
public struct SetupCommand: Equatable {
    public var title: String
    public var executable: String
    public var arguments: [String]
}

/// First run: give the app its own Python and its own copy of the gamemaster package, so no Terminal and no
/// hand-made virtual environment is needed. Planning is pure (and tested); running goes through ProcessRunner.
public enum Bootstrap {
    /// uv (the tool that installs Python), pinned and checksummed so the download is verified.
    public static let uvVersion = "0.13.12"
    public static let uvSHA256 = "d905e1a64548255c3ed1235fc933e5f7d0d5b7351d2b458c715d47577fe1412c"   // GitHub's digest of the asset
    public static let pythonVersion = "3.14"
    public static var uvURL: String {
        "https://github.com/astral-sh/uv/releases/download/\(uvVersion)/uv-aarch64-apple-darwin.tar.gz"
    }

    public static let versionMarker = ".gamemaster-source-version"

    /// `uvOnPath`: a uv that already exists (Homebrew's); the app downloads its own only when there is none.
    public static func plan(supportDir: URL, bundledSource: URL, uvOnPath: String?) -> [SetupCommand] {
        let venv = Runtime.venvDirectory(supportDir: supportDir)
        let downloads = supportDir.appendingPathComponent("downloads")
        let bin = supportDir.appendingPathComponent("bin")
        var commands: [SetupCommand] = []
        var uv = uvOnPath ?? bin.appendingPathComponent("uv").path
        if uvOnPath == nil {
            let archive = downloads.appendingPathComponent("uv-\(uvVersion).tar.gz").path
            commands += [
                SetupCommand(title: "Preparing folders", executable: "/bin/mkdir", arguments: ["-p", downloads.path, bin.path]),
                SetupCommand(title: "Downloading the Python installer", executable: "/usr/bin/curl",
                             arguments: ["-fsSL", "--retry", "3", "-o", archive, uvURL]),
                SetupCommand(title: "Checking the download", executable: "/bin/sh",
                             arguments: ["-c", "echo \"\(uvSHA256)  \(archive)\" | /usr/bin/shasum -a 256 -c -"]),
                SetupCommand(title: "Unpacking the Python installer", executable: "/usr/bin/tar",
                             arguments: ["-xzf", archive, "--strip-components=1", "-C", bin.path]),
            ]
            uv = bin.appendingPathComponent("uv").path
        }
        let python = venv.appendingPathComponent("bin/python").path
        commands += [
            SetupCommand(title: "Installing Python \(pythonVersion)", executable: uv, arguments: ["python", "install", pythonVersion]),
            SetupCommand(title: "Creating GameMaster's environment", executable: uv,
                         arguments: ["venv", "--python", pythonVersion, "--allow-existing", venv.path]),
            SetupCommand(title: "Installing GameMaster", executable: uv,
                         arguments: ["pip", "install", "--python", python, "--reinstall", bundledSource.path]),
            SetupCommand(title: "Checking GameMaster", executable: python, arguments: ["-m", "gamemaster", "detect", "/", "--json"]),
        ]
        return commands
    }

    /// True when the environment was built from this exact copy of the package.
    public static func isCurrent(supportDir: URL, bundledVersion: String, fileManager: FileManager = .default) -> Bool {
        let marker = Runtime.venvDirectory(supportDir: supportDir).appendingPathComponent(versionMarker)
        guard let text = try? String(contentsOf: marker, encoding: .utf8) else { return false }
        return text.trimmingCharacters(in: .whitespacesAndNewlines) == bundledVersion
    }

    public static func markCurrent(supportDir: URL, bundledVersion: String) throws {
        let marker = Runtime.venvDirectory(supportDir: supportDir).appendingPathComponent(versionMarker)
        try bundledVersion.write(to: marker, atomically: true, encoding: .utf8)
    }
}
