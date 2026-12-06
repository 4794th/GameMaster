import Foundation

// The events `gamemaster ... --json` prints, one JSON object per line (see gamemaster/events.py and the README).

public struct Stage: Equatable {
    public var index: Int
    public var total: Int
    public var name: String
    public var percent: Int?
    public var done: Bool
}

public enum StageProgress {
    /// How far through the whole build a stage event puts us, 0 to 1: finished stages count fully, the running one by
    /// its own percentage when it has one. The total can change as a build learns more steps, so callers keep the
    /// largest value seen (see BuildModel).
    public static func fraction(of s: Stage) -> Double {
        guard s.total > 0 else { return 0 }
        let within = s.done ? 1.0 : min(max(Double(s.percent ?? 0) / 100, 0), 1)
        return min(max((Double(s.index - 1) + within) / Double(s.total), 0), 1)
    }
}

public struct Requirement: Equatable, Identifiable {
    public var id: String
    public var name: String
    public var ok: Bool
    public var detail: String
    public var hint: String
    public var fixable: Bool
    public var optional: Bool
}

public struct Device: Equatable, Identifiable {
    public var id: String { udid }
    public var udid: String
    public var name: String
    public var model: String
    public var os: String
    public var connected: Bool
    public var paired: Bool
}

public struct Team: Equatable, Identifiable {
    public var id: String
    public var name: String
}

public struct Problem: Equatable {
    public var code: String
    public var message: String
}

public struct WorkFolder: Equatable, Identifiable {
    public var id: String { path }
    public var name: String
    public var path: String
    public var bytes: Int64

    public init(name: String, path: String, bytes: Int64) {
        self.name = name
        self.path = path
        self.bytes = bytes
    }
}

public struct PlanStep: Equatable {
    public var argv: [String]
    public var cwd: String
}

/// A game already unpacked on this Mac (for example by the porter), reusable instead of unpacking a repack again.
public struct EarlierUnpack: Equatable, Identifiable {
    public var id: String { path }
    public var name: String
    public var path: String
    public var kind: String
    public var bytes: Int64
}

/// What `gamemaster extract` found inside an unpacked repack.
public struct Unpacked: Equatable {
    public var folder: String                 // where it was unpacked
    public var kind: String                   // switch1, switch2 or windows
    public var input: String                  // what to build: a clean folder (Switch) or the unpacked folder (Windows)
    public var files: [String]                // the Switch game files found
    public var emulator: Bool                 // the repack also shipped an emulator, which is ignored
    public var targets: [String: [String]]
    public var keys: String?                  // the path of a prod.keys found in the repack (never its contents)
}

public struct DiskInfo: Equatable {
    public var path: String
    public var freeBytes: Int64
    public var totalBytes: Int64
    public var workRoot: String
    public var workBytes: Int64
}

public enum GMEvent: Equatable {
    case line(String)
    case stage(Stage)
    case error(code: String, message: String)
    case done(Int32)
    case plan([PlanStep])
    case detect(kind: String, targets: [String: [String]])
    case doctor([Problem])
    case requirement(Requirement)
    case devices([Device])
    case teams([Team])
    case disk(DiskInfo)
    case unpacked(Unpacked)
    case earlierUnpacks([EarlierUnpack])
    case cleanup(choice: String, freedBytes: Int64)
    case workFolders(root: String, totalBytes: Int64, folders: [WorkFolder])
    case cleaned(freedBytes: Int64, folders: Int, dryRun: Bool)
    case unknown(String)          // not JSON, or an event this app does not know

    /// One line of the CLI's output as an event. Anything unparseable comes back as `.unknown`, never an error.
    public static func parse(_ line: String) -> GMEvent {
        guard let data = line.data(using: .utf8),
              let obj = try? JSONSerialization.jsonObject(with: data) as? [String: Any],
              let name = obj["event"] as? String else { return .unknown(line) }
        func str(_ k: String) -> String { obj[k] as? String ?? "" }
        func int64(_ k: String) -> Int64 { (obj[k] as? NSNumber)?.int64Value ?? 0 }
        func bool(_ k: String) -> Bool { (obj[k] as? Bool) ?? false }
        func list(_ k: String) -> [[String: Any]] { obj[k] as? [[String: Any]] ?? [] }
        switch name {
        case "line":
            return .line(str("text"))
        case "stage":
            return .stage(Stage(index: (obj["index"] as? Int) ?? 0, total: (obj["total"] as? Int) ?? 0,
                                name: str("name"), percent: obj["percent"] as? Int, done: bool("done")))
        case "error":
            return .error(code: str("code"), message: str("message"))
        case "done":
            return .done(Int32(truncatingIfNeeded: (obj["code"] as? Int) ?? 0))
        case "plan":
            return .plan(list("steps").map { PlanStep(argv: $0["argv"] as? [String] ?? [], cwd: $0["cwd"] as? String ?? "") })
        case "detect":
            return .detect(kind: str("kind"), targets: obj["targets"] as? [String: [String]] ?? [:])
        case "doctor":
            return .doctor(list("problems").map { Problem(code: $0["code"] as? String ?? "error", message: $0["message"] as? String ?? "") })
        case "requirement":
            return .requirement(Requirement(id: str("id"), name: str("name"), ok: bool("ok"), detail: str("detail"),
                                            hint: str("hint"), fixable: bool("fixable"), optional: bool("optional")))
        case "devices":
            return .devices(list("devices").map {
                Device(udid: $0["udid"] as? String ?? "", name: $0["name"] as? String ?? "", model: $0["model"] as? String ?? "",
                       os: $0["os"] as? String ?? "", connected: $0["connected"] as? Bool ?? false, paired: $0["paired"] as? Bool ?? false)
            })
        case "teams":
            return .teams(list("teams").map { Team(id: $0["id"] as? String ?? "", name: $0["name"] as? String ?? "") })
        case "disk":
            return .disk(DiskInfo(path: str("path"), freeBytes: int64("free_bytes"), totalBytes: int64("total_bytes"),
                                  workRoot: str("work_root"), workBytes: int64("work_bytes")))
        case "unpacked":
            return .unpacked(Unpacked(folder: str("folder"), kind: str("kind"), input: str("input"),
                                      files: obj["files"] as? [String] ?? [], emulator: bool("emulator"),
                                      targets: obj["targets"] as? [String: [String]] ?? [:],
                                      keys: obj["keys"] as? String))
        case "earlier_unpacks":
            return .earlierUnpacks(list("folders").map {
                EarlierUnpack(name: $0["name"] as? String ?? "", path: $0["path"] as? String ?? "",
                              kind: $0["kind"] as? String ?? "", bytes: ($0["bytes"] as? NSNumber)?.int64Value ?? 0)
            })
        case "cleanup":
            return .cleanup(choice: str("choice"), freedBytes: int64("freed_bytes"))
        case "work_folders":
            return .workFolders(root: str("root"), totalBytes: int64("total_bytes"), folders: list("folders").map {
                WorkFolder(name: $0["name"] as? String ?? "", path: $0["path"] as? String ?? "",
                           bytes: ($0["bytes"] as? NSNumber)?.int64Value ?? 0)
            })
        case "cleaned":
            return .cleaned(freedBytes: int64("freed_bytes"), folders: (obj["folders"] as? Int) ?? 0, dryRun: bool("dry_run"))
        default:
            return .unknown(line)
        }
    }
}

/// Turns chunks of process output into whole lines.
public struct LineSplitter {
    private var buffer = Data()
    public init() {}

    public mutating func feed(_ data: Data) -> [String] {
        buffer.append(data)
        var lines: [String] = []
        while let newline = buffer.firstIndex(of: 0x0A) {
            let lineData = buffer[buffer.startIndex..<newline]
            lines.append(String(decoding: lineData, as: UTF8.self))
            buffer.removeSubrange(buffer.startIndex...newline)
        }
        return lines
    }

    /// What is left when the process ends without a final newline.
    public mutating func flush() -> [String] {
        defer { buffer.removeAll() }
        return buffer.isEmpty ? [] : [String(decoding: buffer, as: UTF8.self)]
    }
}
