import SwiftUI
import AppKit
import Foundation
import GameMasterCore

/// `GameMaster --bootstrap` runs the first-run setup without a window and prints what happens, then checks the new
/// environment with `gamemaster setup --json`. It is how the first run is tested on a clean account (GAMEMASTER_HOME)
/// and in CI.
enum Headless {
    /// Foundation's Process reports that a program ended through the run loop, so waiting has to keep it turning.
    private final class Flag { var done = false; var code: Int32 = -1 }

    private static func wait(for flag: Flag, timeout: TimeInterval = 1800) {
        let deadline = Date().addingTimeInterval(timeout)
        while !flag.done && Date() < deadline { RunLoop.current.run(mode: .default, before: Date().addingTimeInterval(0.05)) }
    }

    /// `GameMaster --render-finished out.png [icon.png]` draws the success screen to an image, without a window, so
    /// its look can be checked where the screen cannot be captured (and in CI).
    @MainActor private static func renderFinished(to path: String, icon: NSImage?) -> Int32 {
        let app = AppModel()
        let model = app.build
        model.displayName = "Prince of Persia - The Lost Crown"
        model.outcome = .success
        model.options.target = .ios
        model.options.install = true
        model.finishIcon = icon
        model.workFolder = WorkFolder(name: "Prince-of-Persia---The-Lost-Crown", path: "/tmp/sample", bytes: 22_230_000_000)
        let view = FinishedStep(model: model)
            .environmentObject(app)
            .padding(24)
            .frame(width: 780)
            .background(Color(red: 0.15, green: 0.15, blue: 0.16))
            .environment(\.colorScheme, .dark)
        let renderer = ImageRenderer(content: view)
        renderer.scale = 2
        guard let image = renderer.nsImage, let tiff = image.tiffRepresentation,
              let png = NSBitmapImageRep(data: tiff)?.representation(using: .png, properties: [:]) else { return 1 }
        do { try png.write(to: URL(fileURLWithPath: path)) } catch { return 2 }
        print("wrote \(path)")
        return 0
    }

    static func run(_ args: [String]) -> Int32? {
        if let i = args.firstIndex(of: "--render-finished"), args.count > i + 1 {
            let icon = args.count > i + 2 ? NSImage(contentsOfFile: args[i + 2]) : nil
            return MainActor.assumeIsolated { renderFinished(to: args[i + 1], icon: icon) }
        }
        guard args.contains("--bootstrap") else { return nil }
        setvbuf(stdout, nil, _IOLBF, 0)
        let home = Runtime.homeDirectory()
        let support = Runtime.supportDirectory(home: home)
        print("home: \(home.path)")
        guard let source = Bundle.main.url(forResource: "gamemaster-src", withExtension: nil) else {
            print("this binary has no bundled gamemaster-src (run the packaged app)")
            return 2
        }
        let version = Bundle.main.object(forInfoDictionaryKey: "GameMasterSourceVersion") as? String ?? "dev"
        let uv = Bootstrap.existingUV(supportDir: support)
        print("uv: \(uv ?? "none on this Mac, it will be downloaded")")
        let plan = Bootstrap.plan(supportDir: support, bundledSource: source, uvOnPath: uv)
        var env = ProcessInfo.processInfo.environment
        env["PATH"] = Runtime.searchPath(supportDir: support, existing: env["PATH"])
        for (i, command) in plan.enumerated() {
            print("[\(i + 1)/\(plan.count)] \(command.title)")
            let flag = Flag()
            do {
                try ProcessRunner().start(executable: URL(fileURLWithPath: command.executable), arguments: command.arguments,
                                          environment: env.merging(command.environment) { _, new in new }, onLine: { print("    \($0)") },
                                          onExit: { flag.code = $0; flag.done = true })
            } catch {
                print("    could not start: \(error.localizedDescription)")
                return 3
            }
            wait(for: flag)
            if !flag.done { print("timed out"); return 6 }
            if flag.code != 0 { print("failed (exit \(flag.code))"); return 1 }
        }
        try? FileManager.default.createDirectory(at: support, withIntermediateDirectories: true)
        try? Bootstrap.markCurrent(supportDir: support, bundledVersion: version)
        try? Runtime.managedConfig(supportDir: support, home: home)
            .write(to: support.appendingPathComponent("config.toml"), atomically: true, encoding: .utf8)
        guard let runtime = Runtime.locate(home: home) else { print("the environment was built but the CLI is missing"); return 4 }
        print("cli: \(runtime.cli.path) (\(runtime.source))")
        let finished = Flag()
        var rows: [String] = []
        do {
            try CLIRunner(runtime: runtime).start(Commands.setup,
                                                  baseEnvironment: ProcessInfo.processInfo.environment,
                                                  onEvent: { if case .requirement(let r) = $0 { rows.append("\(r.ok ? "ok     " : "MISSING") \(r.id)\(r.optional ? " (optional)" : "")") } },
                                                  onExit: { _ in finished.done = true })
        } catch { print("could not run the CLI: \(error.localizedDescription)"); return 4 }
        wait(for: finished, timeout: 120)
        print("setup check through the new environment:")
        rows.forEach { print("    \($0)") }
        return rows.isEmpty ? 5 : 0
    }
}
