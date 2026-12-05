import SwiftUI
import GameMasterCore

/// The storage screen: how much room GameMaster's work files take, and a button to clear them.
@MainActor
final class StorageModel: ObservableObject {
    unowned let app: AppModel
    @Published var folders: [WorkFolder] = []
    @Published var disk: DiskInfo?
    @Published var loading = false
    @Published var message: String?

    init(app: AppModel) {
        self.app = app
    }

    var totalBytes: Int64 { folders.reduce(0) { $0 + $1.bytes } }

    func refresh() {
        guard let runtime = app.runtime else { return }
        loading = true
        Task {
            let cli = CLIRunner(runtime: runtime)
            if let w = try? await cli.collect(Commands.listWork) {
                for case .workFolders(_, _, let list) in w.events { folders = list }
            }
            if let d = try? await cli.collect(Commands.disk()) {
                for case .disk(let info) in d.events { disk = info }
            }
            loading = false
        }
    }

    /// `level`: "cheap" removes only the Xcode build output, "all" the whole folder.
    func clean(_ folder: WorkFolder?, level: String) {
        guard let runtime = app.runtime else { return }
        let args = folder.map { Commands.clean(name: $0.name, level: level) } ?? Commands.cleanAll(level: level)
        Task {
            let found = try? await CLIRunner(runtime: runtime).collect(args)
            message = nil
            for case .cleaned(let freed, _, _) in found?.events ?? [] {
                message = "Freed " + ByteCountFormatter.string(fromByteCount: freed, countStyle: .file) + "."
            }
            for case .error(let code, let text) in found?.events ?? [] {
                message = ErrorCatalog.describe(code: code, message: text).explanation
            }
            refresh()
        }
    }
}

func formatBytes(_ n: Int64) -> String {
    ByteCountFormatter.string(fromByteCount: n, countStyle: .file)
}
