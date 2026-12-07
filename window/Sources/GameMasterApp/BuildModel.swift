import SwiftUI
import AppKit
import GameMasterCore

/// The build wizard: choose, options, review, running, finished. All decisions are made by the CLI; this class only
/// collects the choices, runs `gamemaster build --json` and turns its events into something to show.
@MainActor
final class BuildModel: ObservableObject {
    enum Step { case choose, unpack, options, review, running, finished }
    enum Outcome: Equatable {
        case success
        case cancelled
        case failed(FriendlyError)
    }

    unowned let app: AppModel

    @Published var step: Step = .choose
    @Published var options = BuildOptions(input: "")
    @Published var displayName = ""
    @Published var kind: String?
    @Published var targets: [String: [String]] = [:]
    @Published var detecting = false

    // iPhone
    @Published var devices: [Device] = []
    @Published var teams: [Team] = []
    @Published var loadingPhone = false
    @Published var phoneChecked = false

    // A repack is unpacked first; what is inside decides what can be built
    @Published var unpacking = false
    @Published var unpackLog: [String] = []
    @Published var unpackError: FriendlyError?
    @Published var unpacked: Unpacked?
    @Published var earlier: [EarlierUnpack] = []
    @Published var reusing = false
    @Published var unpackStage: Stage?          // how far the unpack has got (an estimate from the size on disk)
    private var unpackCLI: CLIRunner?
    private var unpackActivity: NSObjectProtocol?

    // Review
    @Published var disk: DiskInfo?

    // Running and finished
    @Published var currentStage: Stage?
    @Published var finishedStages: [String] = []
    @Published var progress: Double = 0                 // 0 to 1 over the whole build; never goes backwards
    private var finishedKeys = Set<String>()
    @Published var logLines: [String] = []
    @Published var outcome: Outcome?
    @Published var workFolder: WorkFolder?
    @Published var workPath: String?                 // stays even after "Keep them" hides the cleanup card
    @Published var cleanupMessage: String?
    @Published var finishIcon: NSImage?              // what the finished screen shows for the game

    private var cli: CLIRunner?
    private var lastError: FriendlyError?
    private var activity: NSObjectProtocol?

    init(app: AppModel) {
        self.app = app
    }

    // MARK: choosing the game

    var inputName: String { WorkFolders.friendlyName(URL(fileURLWithPath: options.input).deletingPathExtension().lastPathComponent) }

    func choose(_ url: URL) {
        options = BuildOptions(input: url.path)
        displayName = inputName
        kind = nil
        targets = [:]
        guard let runtime = app.runtime else { return }
        detecting = true
        Task {
            let found = try? await CLIRunner(runtime: runtime).collect(Commands.detect(url.path))
            for case .detect(let k, let t) in found?.events ?? [] {
                kind = k
                targets = t
            }
            if kind == nil { kind = "unknown" }
            detecting = false
            if !allowedTargets.contains(options.target), let first = allowedTargets.first { options.target = first }
            if isRepack { loadEarlierUnpacks() }
        }
    }

    /// Games already unpacked on this Mac, offered so a repack is not unpacked a second time.
    func loadEarlierUnpacks() {
        guard let runtime = app.runtime else { return }
        Task {
            let found = try? await CLIRunner(runtime: runtime).collect(Commands.earlierUnpacks)
            for case .earlierUnpacks(let list) in found?.events ?? [] { earlier = list }
        }
    }

    /// Every output some engine can make for this input (Switch 2 reaches the iPhone through NX2Apple).
    var allowedTargets: [GameMasterCore.Target] {
        let all = Set(targets.values.flatMap { $0 })
        return GameMasterCore.Target.allCases.filter { all.contains($0.rawValue) }
    }

    var isRepack: Bool { kind == "repack" }
    var recognised: Bool { isRepack || (kind != nil && kind != "unknown" && !allowedTargets.isEmpty) }

    var kindDescription: String {
        switch kind {
        case "repack": return "A repack: a compressed game package. GameMaster unpacks it first, then you choose what to make from what is inside"
        case "windows": return "A Windows game"
        case "switch1": return "A Nintendo Switch game dump"
        case "switch2": return "A Nintendo Switch 2 game file"
        case "dump": return "A Nintendo Switch game already extracted into folders (no keys file needed)"
        case "unknown": return "GameMaster can't tell what this is"
        default: return ""
        }
    }

    // MARK: unpacking a repack

    /// Unpack the repack into GameMaster's work folder. When it is done, `unpacked` says what is inside.
    func startUnpack(reuse: String? = nil) {
        guard let runtime = app.runtime, !unpacking else { return }
        let source = options.input
        reusing = reuse != nil
        unpackStage = nil
        unpackError = nil
        unpackLog = []
        unpacked = nil
        unpacking = true
        step = .unpack
        unpackActivity = ProcessInfo.processInfo.beginActivity(options: [.idleSystemSleepDisabled, .userInitiated],
                                                               reason: "GameMaster is unpacking a repack")
        let runner = CLIRunner(runtime: runtime)
        unpackCLI = runner
        do {
            try runner.start(Commands.extract(input: source, name: displayName.trimmingCharacters(in: .whitespaces), reuse: reuse),
                             onEvent: { [weak self] event in BuildModel.onMain { self?.handleUnpack(event) } },
                             onExit: { [weak self] code in BuildModel.onMain { self?.finishUnpack(code: code) } })
        } catch {
            unpackError = FriendlyError(title: "Could not start GameMaster", explanation: error.localizedDescription,
                                        actionLabel: nil, action: .none)
            finishUnpack(code: 127)
        }
    }

    private func handleUnpack(_ event: GMEvent) {
        switch event {
        case .line(let text):
            unpackLog.append(text)
            if unpackLog.count > 3000 { unpackLog.removeFirst(500) }
        case .stage(let s): unpackStage = s
        case .error(let code, let message): unpackError = ErrorCatalog.describe(code: code, message: message)
        case .unpacked(let u): unpacked = u
        default: break
        }
    }

    private func finishUnpack(code: Int32) {
        if let unpackActivity { ProcessInfo.processInfo.endActivity(unpackActivity) }
        unpackActivity = nil
        unpacking = false
        if code != 0 && unpackError == nil && !(unpackCLI?.wasCancelled ?? false) {
            unpackError = ErrorCatalog.describe(code: "unpack_failed", message: "")
        }
        NSApp.requestUserAttention(.informationalRequest)
    }

    func cancelUnpack() { unpackCLI?.cancel() }

    /// After a good unpack: carry on with what was found (the game file or folder to build, and the outputs it allows).
    func continueAfterUnpack() {
        guard let u = unpacked else { return }
        options.input = u.input
        kind = u.kind
        targets = u.targets
        if options.keys == nil { options.keys = u.keys }          // a keys file found inside the repack
        if !allowedTargets.contains(options.target), let first = allowedTargets.first { options.target = first }
        step = .options
    }

    /// Delivery in order: the main queue is first-in, first-out, so the last event always comes before the exit.
    static func onMain(_ work: @escaping @MainActor () -> Void) {
        DispatchQueue.main.async { MainActor.assumeIsolated { work() } }
    }

    var needsKeys: Bool { kind == "switch1" }
    var iosSelected: Bool { options.target == .ios }

    /// Switch 2 -> Mac normally uses MacNativeGames; NX2Apple can do it too. Only that one choice is the user's.
    var engineChoiceAvailable: Bool { kind == "switch2" && !iosSelected }
    var macNativeGamesReady: Bool { app.requirements.first { $0.id == "python-3-15" }?.ok ?? true }

    func selectTarget(_ t: GameMasterCore.Target) {
        options.target = t
        if t == .ios {
            options.engine = "nx2apple"
            options.install = true
            options.pushRomfs = true
            loadPhone()
        } else {
            options.engine = options.engine == "nx2apple" && kind == "switch2" ? "nx2apple" : "default"
            options.install = false
        }
    }

    // MARK: the iPhone

    func loadPhone() {
        guard let runtime = app.runtime else { return }
        loadingPhone = true
        Task {
            let cli = CLIRunner(runtime: runtime)
            if let d = try? await cli.collect(Commands.devices) {
                for case .devices(let list) in d.events { devices = list }
            }
            if let t = try? await cli.collect(Commands.teams) {
                for case .teams(let list) in t.events { teams = list }
            }
            if options.team == nil { options.team = teams.first?.id }
            if options.device == nil { options.device = devices.first(where: { $0.connected })?.udid }
            loadingPhone = false
            phoneChecked = true
        }
    }

    // MARK: validation

    /// Why the wizard can't go on yet, in words for the user; nil when it can.
    var problem: String? {
        if displayName.trimmingCharacters(in: .whitespaces).isEmpty { return "Give the app a name." }
        if needsKeys && (options.keys ?? "").isEmpty { return "Choose your prod.keys file (Switch 1 games are encrypted)." }
        if iosSelected && options.install {
            if (options.team ?? "").isEmpty { return "Choose your Apple team. If none is listed, add your Apple ID in Xcode first." }
            if devices.filter(\.connected).isEmpty { return "Connect your iPhone with a cable, unlock it and tap Trust, then press Refresh." }
        }
        return nil
    }

    func review() {
        step = .review
        guard let runtime = app.runtime else { return }
        Task {
            let found = try? await CLIRunner(runtime: runtime).collect(Commands.disk(out: options.out))
            for case .disk(let info) in found?.events ?? [] { disk = info }
        }
    }

    /// A rough, honest estimate shown before starting. Real numbers: one Switch 2 game left about 77 GB of work files.
    var estimate: (needGB: Int, text: String) {
        switch kind {
        case "repack": return (15, "A repack needs roughly 15 GB of free space while it builds.")
        case "windows": return (15, "A Windows game needs roughly 15 GB of free space while it is wrapped.")
        case "switch1", "switch2": return (100, "A Switch game can use 50 to 100 GB while it builds. You can clear most of it afterwards.")
        default: return (0, "")
        }
    }

    var enoughSpace: Bool {
        guard let disk else { return true }
        return disk.freeBytes >= Int64(estimate.needGB) * 1_000_000_000
    }

    // MARK: running

    func start() {
        guard let runtime = app.runtime else { return }
        var o = options
        o.name = displayName.trimmingCharacters(in: .whitespaces)
        o.cleanup = .keep                      // the app asks after the build, on the finished screen
        if !iosSelected { o.install = false; o.icon = nil; o.fallbackIcon = nil; o.pushRomfs = false }
        step = .running
        outcome = nil
        lastError = nil
        currentStage = nil
        finishedStages = []
        finishedKeys = []
        progress = 0
        logLines = []
        workFolder = nil
        workPath = nil
        finishIcon = nil
        cleanupMessage = nil
        activity = ProcessInfo.processInfo.beginActivity(options: [.idleSystemSleepDisabled, .userInitiated],
                                                          reason: "GameMaster is building a game")
        let runner = CLIRunner(runtime: runtime)
        cli = runner
        do {
            try runner.start(o.arguments(),
                             onEvent: { [weak self] event in BuildModel.onMain { self?.handle(event) } },
                             onExit: { [weak self] code in BuildModel.onMain { self?.finish(code: code, name: o.name ?? "") } })
        } catch {
            lastError = FriendlyError(title: "Could not start GameMaster", explanation: error.localizedDescription,
                                      actionLabel: nil, action: .none)
            finish(code: 127, name: o.name ?? "")
        }
    }

    private func handle(_ event: GMEvent) {
        switch event {
        case .stage(let s):
            let key = "\(s.index)/\(s.name)"
            if s.done {
                finishedKeys.insert(key)
                if !finishedStages.contains(s.name) { finishedStages.append(s.name) }
                if currentStage?.name == s.name { currentStage = nil }
            } else if !finishedKeys.contains(key) {          // a late update for a step that already finished
                currentStage = s
            }
            progress = max(progress, StageProgress.fraction(of: s))
        case .line(let text):
            logLines.append(text)
            if logLines.count > 3000 { logLines.removeFirst(500) }
        case .error(let code, let message):
            lastError = ErrorCatalog.describe(code: code, message: message)
        default:
            break
        }
    }

    private func finish(code: Int32, name: String) {
        if let activity { ProcessInfo.processInfo.endActivity(activity) }
        activity = nil
        let cancelled = cli?.wasCancelled ?? false
        if cancelled {
            outcome = .cancelled
        } else if code == 0 && lastError == nil {
            progress = 1
            outcome = .success
            finishIcon = computeIcon()
        } else {
            outcome = .failed(lastError ?? ErrorCatalog.describe(code: "build_stopped", message: ""))
        }
        step = .finished
        NSApp.requestUserAttention(.informationalRequest)
        if outcome == .success { refreshWorkFolder() }
    }

    func cancel() { cli?.cancel() }

    // MARK: after the build

    /// The finished app or IPA, when the build wrote one to a place we can show.
    var resultURL: URL? {
        guard outcome == .success, !(iosSelected && options.install) else { return nil }
        let out = options.out.map { URL(fileURLWithPath: $0) } ?? app.home.appendingPathComponent("Applications")
        let file = out.appendingPathComponent(displayName + (iosSelected ? ".ipa" : ".app"))
        return FileManager.default.fileExists(atPath: file.path) ? file : nil
    }

    var installedOnPhone: Bool { outcome == .success && iosSelected && options.install }

    /// The icon for the finished game: the image chosen in the options, else the game's own icon from its extracted
    /// files, else (for a Mac app) the icon of the app that was built. nil shows a generic game symbol.
    private func computeIcon() -> NSImage? {
        if let url = GameIcon.file(chosen: options.icon, workFolder: workPath), let image = NSImage(contentsOf: url) { return image }
        if let app = resultURL { return NSWorkspace.shared.icon(forFile: app.path) }
        return nil
    }

    /// The work files this build left (only iPhone builds through NX2Apple keep a work folder).
    func refreshWorkFolder() {
        guard let runtime = app.runtime else { return }
        let slug = WorkFolders.slug(displayName)
        Task {
            let found = try? await CLIRunner(runtime: runtime).collect(Commands.listWork)
            for case .workFolders(_, _, let folders) in found?.events ?? [] {
                workFolder = folders.first { $0.name == slug }
                workPath = workFolder?.path
            }
            finishIcon = computeIcon()
        }
    }

    func cleanUp(level: String) {
        guard let runtime = app.runtime else { return }
        Task {
            let found = try? await CLIRunner(runtime: runtime).collect(Commands.clean(name: displayName, level: level))
            for case .cleaned(let freed, _, _) in found?.events ?? [] {
                cleanupMessage = "Freed " + ByteCountFormatter.string(fromByteCount: freed, countStyle: .file) + "."
            }
            for case .error(let code, let message) in found?.events ?? [] {
                cleanupMessage = ErrorCatalog.describe(code: code, message: message).explanation
            }
            refreshWorkFolder()
            app.storage.refresh()
        }
    }

    func reset() {
        step = .choose
        options = BuildOptions(input: "")
        displayName = ""
        kind = nil
        targets = [:]
        outcome = nil
        workFolder = nil
        workPath = nil
        finishIcon = nil
        cleanupMessage = nil
        disk = nil
        unpacked = nil
        unpackError = nil
        unpackLog = []
        unpacking = false
        reusing = false
        unpackStage = nil
        earlier = []
    }

    func backToOptions() { step = .options }

    var logName: String { displayName.trimmingCharacters(in: .whitespaces) }
}

extension AppModel {
    func reveal(_ url: URL) { NSWorkspace.shared.activateFileViewerSelecting([url]) }
}
