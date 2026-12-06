import SwiftUI
import AppKit
import GameMasterCore

struct StorageView: View {
    @EnvironmentObject var app: AppModel

    var body: some View { StorageList(model: app.storage).onAppear { app.storage.refresh() } }
}

struct StorageList: View {
    @ObservedObject var model: StorageModel
    @State private var folderToDelete: WorkFolder?
    @State private var confirmDeleteAll = false

    var body: some View {
        ScrollView {
            VStack(alignment: .leading, spacing: 16) {
                HStack {
                    Text("Storage").font(.largeTitle.bold())
                    Spacer()
                    if model.loading { ProgressView().controlSize(.small) }
                    if let root = model.disk?.workRoot, !root.isEmpty {
                        Button("Open in Finder") { StorageList.open(root) }
                    }
                    Button("Refresh") { model.refresh() }
                }
                if let disk = model.disk {
                    GroupBox {
                        VStack(alignment: .leading, spacing: 8) {
                            Text("\(formatBytes(disk.freeBytes)) free of \(formatBytes(disk.totalBytes)) on this Mac.")
                            ProgressView(value: Double(disk.totalBytes - disk.freeBytes), total: Double(max(disk.totalBytes, 1)))
                        }.frame(maxWidth: .infinity, alignment: .leading).padding(6)
                    }
                }
                Text("GameMaster keeps each game's extracted files so building it again is quick. They take \(formatBytes(model.totalBytes)) now.")
                    .foregroundStyle(.secondary)
                if model.folders.isEmpty {
                    Label("GameMaster has no work files on this Mac.", systemImage: "checkmark.circle").foregroundStyle(.secondary)
                } else {
                    GroupBox {
                        VStack(alignment: .leading, spacing: 14) {
                            ForEach(model.folders) { folder in
                                HStack {
                                    VStack(alignment: .leading) {
                                        Text(folder.name).font(.headline)
                                        Text(formatBytes(folder.bytes)).foregroundStyle(.secondary)
                                    }
                                    Spacer()
                                    Button("Open in Finder") { StorageList.open(folder.path) }
                                    Button("Clear build output") { model.clean(folder, level: "cheap") }
                                    Button("Delete") { folderToDelete = folder }.foregroundStyle(.red)
                                }
                            }
                        }.frame(maxWidth: .infinity, alignment: .leading).padding(6)
                    }
                    // Under the list, and red: this one removes every game's work files at once.
                    HStack {
                        Spacer()
                        Button("Delete everything") { confirmDeleteAll = true }
                            .buttonStyle(.borderedProminent)
                            .tint(.red)
                    }
                }
                if let message = model.message { Label(message, systemImage: "checkmark.circle").foregroundStyle(.secondary) }
                Text("Only files GameMaster made are ever deleted. Your games, your finished apps and anything else on your Mac are never touched.")
                    .font(.caption).foregroundStyle(.secondary)
            }
            .padding(24)
            .frame(maxWidth: 760, alignment: .leading)
            .frame(maxWidth: .infinity)
        }
        .confirmationDialog("Delete the work files of \(folderToDelete?.name ?? "this game")?",
                            isPresented: Binding(get: { folderToDelete != nil }, set: { if !$0 { folderToDelete = nil } }),
                            presenting: folderToDelete) { folder in
            Button("Delete", role: .destructive) { model.clean(folder, level: "all") }
        } message: { folder in
            Text("This removes \(formatBytes(folder.bytes)). Building this game again starts from scratch.")
        }
        .confirmationDialog("Delete all of GameMaster's work files?", isPresented: $confirmDeleteAll) {
            Button("Delete everything", role: .destructive) { model.clean(nil, level: "all") }
        } message: {
            Text("This removes \(formatBytes(model.totalBytes)) for every game. Building any of them again starts from scratch.")
        }
    }

    /// Show a folder in Finder (opening it, not just selecting it in its parent).
    static func open(_ path: String) {
        NSWorkspace.shared.open(URL(fileURLWithPath: path, isDirectory: true))
    }
}
