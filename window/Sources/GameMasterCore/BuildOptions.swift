import Foundation

public enum Target: String, CaseIterable {
    case mac, ios
}

/// What to do with the work files after a successful build (`--cleanup`). The app always passes an explicit answer,
/// so the CLI never has to ask.
public enum CleanupChoice: String, CaseIterable {
    case keep, cheap, all
}

/// Every option of `gamemaster build`, and the exact arguments it becomes. No build logic lives in the app.
public struct BuildOptions: Equatable {
    public var input: String
    public var target: Target = .mac
    public var name: String?
    public var out: String?
    public var keys: String?
    public var engine: String = "default"            // default | mng | nx2apple
    public var romfsSeparate = false
    public var shaderFiles = false
    public var icon: String?
    public var fallbackIcon: String?
    public var install = false
    public var team: String?
    public var device: String?
    public var pushRomfs = false
    public var workDir: String?
    public var cleanup: CleanupChoice = .keep
    public var dryRun = false

    public init(input: String) {
        self.input = input
    }

    public func arguments() -> [String] {
        var a = ["build", input, "--target", target.rawValue, "--json", "--cleanup", cleanup.rawValue]
        func add(_ flag: String, _ value: String?) {
            if let value, !value.isEmpty { a += [flag, value] }
        }
        add("--name", name)
        add("--out", out)
        add("--keys", keys)
        if engine != "default" { a += ["--engine", engine] }
        if romfsSeparate { a += ["--romfs", "separate"] }
        if shaderFiles { a.append("--shader-files") }
        add("--icon", icon)
        add("--fallback-icon", fallbackIcon)
        if install {
            a.append("--install")
            add("--team", team)
            add("--device", device)
            if pushRomfs { a.append("--push-romfs") }
        }
        add("--work-dir", workDir)
        if dryRun { a.append("--dry-run") }
        return a
    }
}

public enum Commands {
    public static func detect(_ input: String) -> [String] { ["detect", input, "--json"] }
    public static func extract(input: String, name: String, reuse: String? = nil) -> [String] {
        var a = ["extract", input, "--name", name, "--json"]
        if let reuse, !reuse.isEmpty { a += ["--reuse", reuse] }
        return a
    }
    public static let earlierUnpacks = ["earlier-unpacks", "--json"]
    public static let setup = ["setup", "--json"]
    public static func fix(_ id: String) -> [String] { ["setup", "--fix", id, "--json"] }
    public static let doctor = ["doctor", "--json"]
    public static let devices = ["devices", "--json"]
    public static let teams = ["teams", "--json"]
    public static func disk(out: String? = nil) -> [String] {
        var a = ["disk", "--json"]
        if let out, !out.isEmpty { a += ["--out", out] }
        return a
    }
    public static let listWork = ["clean", "--json"]
    public static func clean(name: String, level: String) -> [String] { ["clean", "--name", name, "--level", level, "--json"] }
    public static func cleanAll(level: String) -> [String] { ["clean", "--all", "--level", level, "--json"] }
}
