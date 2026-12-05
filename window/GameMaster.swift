import SwiftUI
import AppKit

// Thin window over the `gamemaster` CLI: pick input, pick target, Start, watch the log.
let cli = FileManager.default.homeDirectoryForCurrentUser.path + "/venvs/gamemaster/bin/gamemaster"

final class Model: ObservableObject {
    @Published var input = ""
    @Published var kind = ""
    @Published var target = "mac"
    @Published var dryRun = false
    @Published var keys = ""
    @Published var log = ""
    @Published var running = false
    private var process: Process?

    var iosAllowed: Bool { kind != "repack" && kind != "unknown" && !kind.isEmpty }

    func pick(file: Bool) {
        let panel = NSOpenPanel()
        panel.canChooseFiles = file
        panel.canChooseDirectories = !file
        if panel.runModal() == .OK, let url = panel.url {
            input = url.path
            detect()
        }
    }

    func detect() {
        let out = run(["detect", input])
        kind = out.trimmingCharacters(in: .whitespacesAndNewlines)
        if !iosAllowed { target = "mac" }
    }

    private func run(_ args: [String]) -> String {
        let p = Process()
        p.executableURL = URL(fileURLWithPath: cli)
        p.arguments = args
        let pipe = Pipe()
        p.standardOutput = pipe
        p.standardError = pipe
        try? p.run()
        p.waitUntilExit()
        return String(data: pipe.fileHandleForReading.readDataToEndOfFile(), encoding: .utf8) ?? ""
    }

    func start() {
        var args = ["build", input, "--target", target]
        if !keys.isEmpty { args += ["--keys", keys] }
        if dryRun { args.append("--dry-run") }
        let p = Process()
        p.executableURL = URL(fileURLWithPath: cli)
        p.arguments = args
        let pipe = Pipe()
        p.standardOutput = pipe
        p.standardError = pipe
        pipe.fileHandleForReading.readabilityHandler = { [weak self] h in
            let s = String(data: h.availableData, encoding: .utf8) ?? ""
            if !s.isEmpty { DispatchQueue.main.async { self?.log += s } }
        }
        p.terminationHandler = { [weak self] proc in
            DispatchQueue.main.async {
                self?.log += "\n[exit \(proc.terminationStatus)]\n"
                self?.running = false
            }
        }
        log = ""
        running = true
        process = p
        do { try p.run() } catch { log = "could not start \(cli): \(error)"; running = false }
    }

    func stop() { process?.interrupt() }   // SIGINT: the CLI cleans up its child processes
}

struct ContentView: View {
    @StateObject var m = Model()
    var body: some View {
        VStack(alignment: .leading, spacing: 10) {
            HStack {
                TextField("Repack folder or dump (.nsp .xci .nup)", text: $m.input)
                    .onSubmit { m.detect() }
                Button("Folder…") { m.pick(file: false) }
                Button("File…") { m.pick(file: true) }
            }
            Text(m.kind.isEmpty ? "" : "Detected: \(m.kind)").foregroundStyle(.secondary)
            Picker("Output", selection: $m.target) {
                Text("Mac").tag("mac")
                Text("iPhone / iPad").tag("ios").disabled(!m.iosAllowed)
            }.pickerStyle(.segmented)
            TextField("prod.keys (Switch 1 only)", text: $m.keys)
            Toggle("Dry run (print the command only)", isOn: $m.dryRun)
            HStack {
                Button("Start") { m.start() }.disabled(m.running || m.kind == "unknown" || m.input.isEmpty)
                Button("Stop") { m.stop() }.disabled(!m.running)
            }
            ScrollView { Text(m.log).font(.system(.caption, design: .monospaced))
                .frame(maxWidth: .infinity, alignment: .leading).textSelection(.enabled) }
                .background(Color(nsColor: .textBackgroundColor))
        }.padding().frame(minWidth: 640, minHeight: 420)
    }
}

@main struct GameMasterApp: App {
    var body: some Scene { WindowGroup("GameMaster") { ContentView() } }
}
