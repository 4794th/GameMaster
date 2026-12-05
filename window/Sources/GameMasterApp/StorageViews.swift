import SwiftUI
import GameMasterCore

struct StorageView: View {
    @EnvironmentObject var app: AppModel

    var body: some View { StorageList(model: app.storage).onAppear { app.storage.refresh() } }
}

struct StorageList: View {
    @ObservedObject var model: StorageModel

    var body: some View {
        ScrollView {
            VStack(alignment: .leading, spacing: 16) {
                HStack {
                    Text("Storage").font(.largeTitle.bold())
                    Spacer()
                    if model.loading { ProgressView().controlSize(.small) }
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
                                    Button("Clear build output") { model.clean(folder, level: "cheap") }
                                    Button("Delete", role: .destructive) { model.clean(folder, level: "all") }
                                }
                            }
                            Divider()
                            HStack {
                                Spacer()
                                Button("Delete everything", role: .destructive) { model.clean(nil, level: "all") }
                            }
                        }.padding(6)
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
    }
}
