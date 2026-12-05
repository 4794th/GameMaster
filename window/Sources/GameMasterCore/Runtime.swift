import Foundation

/// Where the `gamemaster` command-line tool is, and the environment to run it in.
public struct Runtime: Equatable {
    public enum Source: Equatable {
        case managed        // the app's own environment in Application Support (what end users get)
        case override       // GAMEMASTER_CLI, for development
        case developer      // ~/venvs/gamemaster, the author's setup
    }

    public var cli: URL
    public var source: Source
    public var supportDir: URL

    /// The user's home folder. GAMEMASTER_HOME overrides it, so the first run can be tested in an empty account
    /// (FileManager ignores $HOME).
    public static func homeDirectory(environment: [String: String] = ProcessInfo.processInfo.environment) -> URL {
        if let path = environment["GAMEMASTER_HOME"], !path.isEmpty { return URL(fileURLWithPath: path, isDirectory: true) }
        return FileManager.default.homeDirectoryForCurrentUser
    }

    public static func supportDirectory(home: URL) -> URL {
        home.appendingPathComponent("Library/Application Support/GameMaster", isDirectory: true)
    }

    public static func venvDirectory(supportDir: URL) -> URL { supportDir.appendingPathComponent("venv", isDirectory: true) }

    /// Where the app's own Python (installed by uv) lives, so removing the app's folder removes it too.
    public static func pythonDirectory(supportDir: URL) -> URL { supportDir.appendingPathComponent("python", isDirectory: true) }

    public static func locate(home: URL = FileManager.default.homeDirectoryForCurrentUser,
                              environment: [String: String] = ProcessInfo.processInfo.environment,
                              fileManager: FileManager = .default) -> Runtime? {
        let support = supportDirectory(home: home)
        if let path = environment["GAMEMASTER_CLI"], fileManager.isExecutableFile(atPath: path) {
            return Runtime(cli: URL(fileURLWithPath: path), source: .override, supportDir: support)
        }
        let managed = venvDirectory(supportDir: support).appendingPathComponent("bin/gamemaster")
        if fileManager.isExecutableFile(atPath: managed.path) {
            return Runtime(cli: managed, source: .managed, supportDir: support)
        }
        let dev = home.appendingPathComponent("venvs/gamemaster/bin/gamemaster")
        if fileManager.isExecutableFile(atPath: dev.path) {
            return Runtime(cli: dev, source: .developer, supportDir: support)
        }
        return nil
    }

    /// Folders a Finder-launched app does not have on PATH but the build tools need (brew, uv, git, Xcode's tools).
    public static func searchPath(supportDir: URL, existing: String?) -> String {
        var parts = [supportDir.appendingPathComponent("bin").path,
                     "/opt/homebrew/bin", "/opt/homebrew/sbin", "/usr/local/bin", "/usr/bin", "/bin", "/usr/sbin", "/sbin"]
        if let existing, !existing.isEmpty { parts += existing.split(separator: ":").map(String.init) }
        var seen = Set<String>()
        return parts.filter { seen.insert($0).inserted }.joined(separator: ":")
    }

    public func environment(base: [String: String] = ProcessInfo.processInfo.environment) -> [String: String] {
        var env = base
        env["PATH"] = Runtime.searchPath(supportDir: supportDir, existing: base["PATH"])
        env["PYTHONUNBUFFERED"] = "1"
        if source == .managed {      // the app's own backend checkouts; a developer keeps their ~/.config file
            env["GAMEMASTER_CONFIG"] = supportDir.appendingPathComponent("config.toml").path
            env["UV_PYTHON_INSTALL_DIR"] = Runtime.pythonDirectory(supportDir: supportDir).path
        }
        return env
    }

    /// The text of the config file the managed environment uses: backends live under Application Support.
    public static func managedConfig(supportDir: URL, home: URL) -> String {
        let backends = supportDir.appendingPathComponent("backends")
        func q(_ s: String) -> String { "\"" + s.replacingOccurrences(of: "\"", with: "\\\"") + "\"" }
        return """
        # Written by the GameMaster app. Safe to delete; the app writes it again.
        porter_repo = \(q(backends.appendingPathComponent("mac-game-porter").path))
        nx2apple_repo = \(q(backends.appendingPathComponent("NX2Apple").path))
        mng_repo = \(q(backends.appendingPathComponent("MacNativeGames").path))
        default_out = \(q(home.appendingPathComponent("Applications").path))
        work_root = \(q(home.appendingPathComponent("Library/Caches/GameMaster/work").path))

        """
    }
}
