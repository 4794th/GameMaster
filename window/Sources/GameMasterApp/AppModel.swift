import SwiftUI
import AppKit
import GameMasterCore

enum BootstrapState: Equatable {
    case checking
    case ready
    case needed(update: Bool)
    case running(title: String, step: Int, of: Int)
    case failed(String)
    case unavailable                   // no environment and no bundled source: a development run
}

enum Section: Hashable {
    case build, setup, storage
}

/// The whole app's state. It holds no build logic: everything goes through the `gamemaster` command (`--json`).
@MainActor
final class AppModel: ObservableObject {
    // Navigation and first run
    @Published var section: Section = .build
    @Published var showWelcome = !UserDefaults.standard.bool(forKey: "welcomeSeen")

    // The app's own Python environment
    @Published var runtime: Runtime?
    @Published var bootstrap: BootstrapState = .checking
    @Published var bootstrapLog: [String] = []

    // Setup checklist
    @Published var requirements: [Requirement] = []
    @Published var checkingSetup = false
    @Published var fixing: String?
    @Published var fixLog: [String] = []
    @Published var fixError: FriendlyError?

    // Build and storage (Phases 4 to 6) live in their own models, created on demand.
    lazy var build = BuildModel(app: self)
    lazy var storage = StorageModel(app: self)

    let home = Runtime.homeDirectory()
    var supportDir: URL { Runtime.supportDirectory(home: home) }

    private var bundledSource: URL? { Bundle.main.url(forResource: "gamemaster-src", withExtension: nil) }
    private var bundledVersion: String? { Bundle.main.object(forInfoDictionaryKey: "GameMasterSourceVersion") as? String }

    // MARK: first run

    func dismissWelcome() {
        UserDefaults.standard.set(true, forKey: "welcomeSeen")
        showWelcome = false
    }

    func start() {
        let located = Runtime.locate(home: home)
        switch located?.source {
        case .managed?:
            if let v = bundledVersion, !Bootstrap.isCurrent(supportDir: supportDir, bundledVersion: v) {
                bootstrap = .needed(update: true)
            } else {
                useRuntime(located)
            }
        case .override?, .developer?:
            useRuntime(located)
        case nil:
            bootstrap = bundledSource == nil ? .unavailable : .needed(update: false)
        }
    }

    private func useRuntime(_ r: Runtime?) {
        guard let r else { return }
        if r.source == .managed {
            try? FileManager.default.createDirectory(at: supportDir, withIntermediateDirectories: true)
            try? Runtime.managedConfig(supportDir: supportDir, home: home)
                .write(to: supportDir.appendingPathComponent("config.toml"), atomically: true, encoding: .utf8)
        }
        runtime = r
        bootstrap = .ready
        checkSetup()
    }

    // MARK: the app's own environment

    func installEnvironment() {
        guard let source = bundledSource else { bootstrap = .unavailable; return }
        bootstrapLog = []
        Task {
            let plan = Bootstrap.plan(supportDir: supportDir, bundledSource: source,
                                      uvOnPath: Bootstrap.existingUV(supportDir: supportDir))
            for (i, command) in plan.enumerated() {
                bootstrap = .running(title: command.title, step: i + 1, of: plan.count)
                let (code, tail) = await run(command)
                if code != 0 {
                    bootstrap = .failed("\(command.title) did not work (exit \(code)).\n" + tail.suffix(6).joined(separator: "\n"))
                    return
                }
            }
            try? Bootstrap.markCurrent(supportDir: supportDir, bundledVersion: bundledVersion ?? "dev")
            useRuntime(Runtime.locate(home: home))
        }
    }

    private func run(_ command: SetupCommand) async -> (Int32, [String]) {
        await withCheckedContinuation { continuation in
            let runner = ProcessRunner()
            let box = Lines()
            var env = ProcessInfo.processInfo.environment
            env["PATH"] = Runtime.searchPath(supportDir: supportDir, existing: env["PATH"])
            env.merge(command.environment) { _, new in new }
            do {
                try runner.start(executable: URL(fileURLWithPath: command.executable), arguments: command.arguments,
                                 environment: env,
                                 onLine: { [weak self] line in
                                     box.add(line)
                                     Task { @MainActor in self?.bootstrapLog.append(line) }
                                 },
                                 onExit: { code in continuation.resume(returning: (code, box.all)) })
            } catch {
                continuation.resume(returning: (127, ["could not start \(command.executable): \(error.localizedDescription)"]))
            }
        }
    }

    // MARK: setup checklist

    func checkSetup() {
        guard let runtime else { return }
        checkingSetup = true
        Task {
            let found = try? await CLIRunner(runtime: runtime).collect(Commands.setup)
            requirements = found?.events.compactMap { if case .requirement(let r) = $0 { return r } else { return nil } } ?? []
            checkingSetup = false
        }
    }

    var requiredMissing: [Requirement] { requirements.filter { !$0.ok && !$0.optional } }
    var setupComplete: Bool { !requirements.isEmpty && requiredMissing.isEmpty }

    /// Run the fix for one requirement through `gamemaster setup --fix`.
    func fix(_ r: Requirement) {
        guard let runtime, fixing == nil else { return }
        fixing = r.id
        fixLog = []
        fixError = nil
        let cli = CLIRunner(runtime: runtime)
        do {
            try cli.start(Commands.fix(r.id),
                          onEvent: { [weak self] event in
                              Task { @MainActor in
                                  switch event {
                                  case .line(let text): self?.fixLog.append(text)
                                  case .error(let code, let message): self?.fixError = ErrorCatalog.describe(code: code, message: message)
                                  default: break
                                  }
                              }
                          },
                          onExit: { [weak self] _ in
                              Task { @MainActor in
                                  self?.fixing = nil
                                  self?.checkSetup()
                              }
                          })
        } catch {
            fixing = nil
            fixError = FriendlyError(title: "Could not start", explanation: error.localizedDescription, actionLabel: nil, action: .none)
        }
    }

    static let homebrewInstaller = #"/bin/bash -c "$(curl -fsSL https://raw.githubusercontent.com/Homebrew/install/HEAD/install.sh)""#

    /// Homebrew's installer asks for your Mac password, so it has to run in Terminal: copy the command and open it.
    func installHomebrewInTerminal() {
        NSPasteboard.general.clearContents()
        NSPasteboard.general.setString(AppModel.homebrewInstaller, forType: .string)
        NSWorkspace.shared.open(URL(fileURLWithPath: "/System/Applications/Utilities/Terminal.app"))
    }

    func openXcode() {
        NSWorkspace.shared.open(URL(fileURLWithPath: "/Applications/Xcode.app"))
    }

    func openURL(_ string: String) {
        if let url = URL(string: string) { NSWorkspace.shared.open(url) }
    }

    func openLog(name: String?) {
        let logs = home.appendingPathComponent("Library/Logs/GameMaster")
        if let name, !name.isEmpty {
            let file = logs.appendingPathComponent("\(name).log")
            if FileManager.default.fileExists(atPath: file.path) { NSWorkspace.shared.activateFileViewerSelecting([file]); return }
        }
        NSWorkspace.shared.open(logs)
    }

    /// Run the action an error page offers.
    func perform(_ action: ErrorAction, logName: String? = nil) {
        switch action {
        case .openXcodeSettings: openXcode()
        case .getXcode: openURL("https://developer.apple.com/download/all/")
        case .openSetup: section = .setup
        case .openStorage: section = .storage
        case .openLog: openLog(name: logName)
        case .chooseOtherFolder, .tryAgain, .none: break
        }
    }
}

private final class Lines {
    private let lock = NSLock()
    private var lines: [String] = []
    func add(_ l: String) { lock.lock(); lines.append(l); lock.unlock() }
    var all: [String] { lock.lock(); defer { lock.unlock() }; return lines }
}
