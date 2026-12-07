import SwiftUI
import AppKit
import UniformTypeIdentifiers
import GameMasterCore

struct BuildView: View {
    @EnvironmentObject var app: AppModel

    var body: some View { BuildFlow(model: app.build) }
}

struct BuildFlow: View {
    @ObservedObject var model: BuildModel
    @EnvironmentObject var app: AppModel

    var body: some View {
        ScrollView {
            VStack(alignment: .leading, spacing: 16) {
                if !app.setupComplete && !app.requirements.isEmpty && model.step != .running {
                    HStack {
                        Label("Setup isn't finished yet, so a build may stop early.", systemImage: "exclamationmark.triangle")
                        Spacer()
                        Button("Open setup") { app.section = .setup }
                    }
                    .padding(10).background(RoundedRectangle(cornerRadius: 8).fill(Color.orange.opacity(0.15)))
                }
                switch model.step {
                case .choose: ChooseStep(model: model)
                case .unpack: UnpackStep(model: model)
                case .options: OptionsStep(model: model)
                case .review: ReviewStep(model: model)
                case .running: RunningStep(model: model)
                case .finished: FinishedStep(model: model)
                }
            }
            .padding(24)
            .frame(maxWidth: 760, alignment: .leading)
            .frame(maxWidth: .infinity)
        }
    }
}

// MARK: 1. choose the game

struct ChooseStep: View {
    @ObservedObject var model: BuildModel
    @State private var targeted = false

    var body: some View {
        VStack(alignment: .leading, spacing: 16) {
            Text("Build a game").font(.largeTitle.bold())
            Text("Choose the game you want to turn into an app.").foregroundStyle(.secondary)
            VStack(spacing: 12) {
                Image(systemName: "square.and.arrow.down").font(.system(size: 36)).foregroundStyle(.secondary)
                Text("Drop a game here").font(.headline)
                HStack {
                    Button("Choose a folder…") {
                        if let url = Pick.folder("Choose the game's installer folder (it holds setup.exe and .bin files)") { model.choose(url) }
                    }
                    Button("Choose a file…") {
                        if let url = Pick.file("Choose a Switch game file (.nsp, .xci or .nup)") { model.choose(url) }
                    }
                }
                Text("Windows installer folder, Switch dump (.nsp, .xci) or Switch 2 file (.nup)").font(.caption).foregroundStyle(.secondary)
            }
            .frame(maxWidth: .infinity).padding(30)
            .background(RoundedRectangle(cornerRadius: 14).strokeBorder(style: StrokeStyle(lineWidth: 2, dash: [8]))
                .foregroundStyle(targeted ? Color.accentColor : Color.secondary.opacity(0.5)))
            .onDrop(of: [UTType.fileURL], isTargeted: $targeted) { providers in
                guard let provider = providers.first else { return false }
                _ = provider.loadObject(ofClass: URL.self) { url, _ in
                    if let url { DispatchQueue.main.async { model.choose(url) } }
                }
                return true
            }
            if !model.options.input.isEmpty { chosen }
        }
    }

    @ViewBuilder private var chosen: some View {
        GroupBox {
            VStack(alignment: .leading, spacing: 6) {
                Text(model.options.input).font(.callout).textSelection(.enabled)
                if model.detecting {
                    HStack { ProgressView().controlSize(.small); Text("Looking at it…") }
                } else if model.recognised {
                    Label(model.kindDescription, systemImage: "checkmark.circle.fill").foregroundStyle(.green)
                } else if model.kind != nil {
                    Label("\(model.kindDescription). Choose a Windows installer folder (with setup.exe and .bin files), a Switch .nsp or .xci, or a Switch 2 .nup.",
                          systemImage: "xmark.octagon.fill").foregroundStyle(.red)
                }
            }.frame(maxWidth: .infinity, alignment: .leading).padding(4)
        }
        if model.isRepack {
            GroupBox("Unpack first") {
                VStack(alignment: .leading, spacing: 8) {
                    TextField("Name for this game", text: $model.displayName).textFieldStyle(.roundedBorder)
                    Text("Unpacking takes a while and needs about one and a half times the repack's size in free space. When it finishes, GameMaster tells you what is inside and what you can make from it: a Mac app, an iPhone app, or a Windows game wrapped for the Mac.")
                        .font(.callout).foregroundStyle(.secondary).fixedSize(horizontal: false, vertical: true)
                }.padding(6)
            }
            GroupBox("Already unpacked?") {
                VStack(alignment: .leading, spacing: 8) {
                    if model.earlier.isEmpty {
                        Text("If you unpacked this game before, you can reuse it instead of unpacking again. It is linked, not copied, so it takes no extra space.")
                            .font(.callout).foregroundStyle(.secondary).fixedSize(horizontal: false, vertical: true)
                    } else {
                        Text("These are already unpacked on this Mac. Reusing one is instant and takes no extra space.")
                            .font(.callout).foregroundStyle(.secondary)
                        ForEach(model.earlier) { item in
                            HStack {
                                VStack(alignment: .leading) {
                                    Text(item.name).font(.headline)
                                    Text("\(kindName(item.kind)), \(formatBytes(item.bytes))").font(.caption).foregroundStyle(.secondary)
                                }
                                Spacer()
                                Button("Use this one") { model.startUnpack(reuse: item.path) }
                                    .disabled(model.displayName.trimmingCharacters(in: .whitespaces).isEmpty)
                            }
                        }
                    }
                    Button("Choose another unpacked folder…") {
                        if let url = Pick.folder("Choose the folder where this game was already unpacked") { model.startUnpack(reuse: url.path) }
                    }.disabled(model.displayName.trimmingCharacters(in: .whitespaces).isEmpty)
                }.frame(maxWidth: .infinity, alignment: .leading).padding(6)
            }
        }
        HStack {
            Spacer()
            if model.isRepack {
                Button("Unpack it") { model.startUnpack() }.keyboardShortcut(.defaultAction)
                    .disabled(model.displayName.trimmingCharacters(in: .whitespaces).isEmpty)
            } else {
                Button("Continue") { model.step = .options }.keyboardShortcut(.defaultAction).disabled(!model.recognised)
            }
        }
    }
}

// MARK: 1b. unpack a repack

func kindName(_ kind: String) -> String {
    switch kind {
    case "switch1": return "Switch game"
    case "switch2": return "Switch 2 game"
    case "dump": return "Switch game (extracted)"
    case "windows": return "Windows game"
    default: return kind
    }
}

struct UnpackStep: View {
    @ObservedObject var model: BuildModel
    @EnvironmentObject var app: AppModel

    var body: some View {
        VStack(alignment: .leading, spacing: 16) {
            Text((model.reusing ? "Reusing the unpack of " : "Unpacking ") + model.displayName).font(.largeTitle.bold())
            if model.unpacking {
                if let percent = model.unpackStage?.percent, !model.reusing {
                    VStack(alignment: .leading, spacing: 6) {
                        Text("Unpacking… about \(percent)%").font(.headline)
                        ProgressView(value: Double(percent), total: 100)
                        Text("The percentage is an estimate from how much has been written so far.")
                            .font(.caption).foregroundStyle(.secondary)
                    }
                } else {
                    ProgressView(model.reusing ? "Linking the earlier unpack…" : "Starting the unpack…")
                }
                Label("You can leave this window. GameMaster keeps your Mac awake and tells you when it is done.", systemImage: "clock")
                    .foregroundStyle(.secondary)
                DisclosureGroup("Details") { LogView(lines: model.unpackLog) }
                HStack { Spacer(); Button("Cancel", role: .destructive) { model.cancelUnpack() } }
            } else if let u = model.unpacked {
                found(u)
            } else if let error = model.unpackError {
                ErrorCard(error: error, logName: model.logName)
                HStack { Button("Try again") { model.startUnpack() }; Button("Start over") { model.reset() } }
            } else {
                Text("Unpacking was cancelled. Nothing is lost: starting it again picks up where it stopped.").foregroundStyle(.secondary)
                HStack { Button("Unpack again") { model.startUnpack() }; Button("Start over") { model.reset() } }
            }
        }
    }

    @ViewBuilder private func found(_ u: Unpacked) -> some View {
        Label("Unpacked", systemImage: "checkmark.seal.fill").font(.title2.bold()).foregroundStyle(.green)
        GroupBox("What is inside") {
            VStack(alignment: .leading, spacing: 6) {
                switch u.kind {
                case "switch1": Text("A Nintendo Switch game: \(u.files.joined(separator: ", ")). It can become a Mac app or an iPhone app.")
                case "switch2": Text("A Nintendo Switch 2 game: \(u.files.joined(separator: ", ")). It can become a Mac app or an iPhone app.")
                case "dump": Text("A Nintendo Switch game already extracted into folders. It can become a Mac app or an iPhone app, and needs no keys file.")
                default: Text("A Windows game. It will be wrapped with Wine so it runs on your Mac (this is not a native port, so results vary).")
                }
                if u.emulator {
                    Label("The repack also contains an emulator. GameMaster ignores it: it builds the game itself, not the emulator.",
                          systemImage: "info.circle").foregroundStyle(.secondary)
                }
                if u.keys != nil {
                    Label("A keys file was found inside the repack and will be used. Only where it is shown, never what is in it.",
                          systemImage: "key").foregroundStyle(.secondary)
                } else if u.kind == "switch1" {
                    Label("No keys file was inside. You will choose your own prod.keys in the next step.",
                          systemImage: "key").foregroundStyle(.orange)
                }
            }.frame(maxWidth: .infinity, alignment: .leading).padding(6)
        }
        HStack {
            Button("Start over") { model.reset() }
            Spacer()
            Button("Continue") { model.continueAfterUnpack() }.keyboardShortcut(.defaultAction)
        }
    }
}

// MARK: 2. options

struct OptionsStep: View {
    @ObservedObject var model: BuildModel
    @EnvironmentObject var app: AppModel

    var body: some View {
        VStack(alignment: .leading, spacing: 16) {
            Text("Options").font(.largeTitle.bold())
            GroupBox {
                VStack(alignment: .leading, spacing: 12) {
                    TextField("App name", text: $model.displayName).textFieldStyle(.roundedBorder)
                    if model.allowedTargets.count > 1 {
                        Picker("Make it for", selection: Binding(get: { model.options.target }, set: { model.selectTarget($0) })) {
                            ForEach(model.allowedTargets, id: \.self) { Text($0 == .mac ? "Mac" : "iPhone / iPad").tag($0) }
                        }.pickerStyle(.segmented)
                    } else {
                        Text(model.kind == "windows"
                             ? "A Windows game becomes a Mac app that runs it with Wine."
                             : "This game can be built for the Mac.").foregroundStyle(.secondary)
                    }
                    if model.needsKeys { keysRow }
                    outputRow
                }.padding(6)
            }
            if model.iosSelected { PhoneOptions(model: model) }
            DisclosureGroup("Advanced") { advanced.padding(.top, 6) }
            if let problem = model.problem { Label(problem, systemImage: "info.circle").foregroundStyle(.orange) }
            HStack {
                Button("Back") { model.reset() }
                Spacer()
                Button("Continue") { model.review() }.keyboardShortcut(.defaultAction).disabled(model.problem != nil)
            }
        }
    }

    private var keysRow: some View {
        HStack {
            Text("Switch keys (prod.keys)")
            Spacer()
            Text(model.options.keys.map { URL(fileURLWithPath: $0).lastPathComponent } ?? "not chosen").foregroundStyle(.secondary)
            Button("Choose…") { if let url = Pick.file("Choose your prod.keys file, dumped from your own Switch") { model.options.keys = url.path } }
        }
    }

    private var outputRow: some View {
        HStack {
            Text("Save the app in")
            Spacer()
            Text(model.options.out.map { URL(fileURLWithPath: $0).lastPathComponent } ?? "Applications").foregroundStyle(.secondary)
            Button("Choose…") { if let url = Pick.folder("Choose where the finished app is saved") { model.options.out = url.path } }
            if model.options.out != nil { Button("Reset") { model.options.out = nil } }
        }
    }

    @ViewBuilder private var advanced: some View {
        VStack(alignment: .leading, spacing: 10) {
            if model.engineChoiceAvailable {
                Picker("Helper for Switch 2 on Mac", selection: $model.options.engine) {
                    Text("MacNativeGames (default)").tag("default")
                    Text("NX2Apple").tag("nx2apple")
                }
                if model.options.engine == "default" && !model.macNativeGamesReady {
                    Text("MacNativeGames needs Python 3.15, which isn't set up. Use NX2Apple, or fix it in Setup.").font(.caption).foregroundStyle(.orange)
                }
            }
            if model.iosSelected && !model.options.install {
                Toggle("Keep the game files out of the IPA (smaller file)", isOn: $model.options.romfsSeparate)
                Toggle("Split the shader library into many files", isOn: $model.options.shaderFiles)
            }
            if !model.engineChoiceAvailable && !(model.iosSelected && !model.options.install) {
                Text("Nothing to adjust for this game.").foregroundStyle(.secondary)
            }
        }.frame(maxWidth: .infinity, alignment: .leading)
    }
}

struct PhoneOptions: View {
    @ObservedObject var model: BuildModel
    @EnvironmentObject var app: AppModel

    var body: some View {
        GroupBox("iPhone") {
            VStack(alignment: .leading, spacing: 12) {
                Toggle("Install directly on my iPhone (recommended)", isOn: $model.options.install)
                if model.options.install { install } else {
                    Text("This makes an IPA file. Installing an IPA with another tool can leave the game unable to start, because the memory permission it needs is lost. Installing directly avoids that.")
                        .font(.callout).foregroundStyle(.orange)
                }
                iconRow
                Text("The first time you open the game on the phone, it prepares its graphics. That takes about 20 minutes. Keep the app open and the phone charging.")
                    .font(.callout).foregroundStyle(.secondary)
            }.padding(6)
        }
    }

    @ViewBuilder private var install: some View {
        HStack {
            if model.teams.isEmpty {
                Text(model.phoneChecked ? "No Apple team found. Add your Apple ID in Xcode (Setup shows how), build once, then press Refresh." : "Looking for your Apple team…")
                    .foregroundStyle(.orange)
            } else {
                Picker("Apple team", selection: Binding(get: { model.options.team ?? "" }, set: { model.options.team = $0 })) {
                    ForEach(model.teams) { Text($0.name.isEmpty ? $0.id : "\($0.name) (\($0.id))").tag($0.id) }
                }
            }
        }
        HStack {
            if model.devices.isEmpty {
                Text(model.phoneChecked ? "No iPhone found. Connect it with a cable, unlock it and tap Trust." : "Looking for your iPhone…").foregroundStyle(.orange)
            } else {
                Picker("iPhone", selection: Binding(get: { model.options.device ?? "" }, set: { model.options.device = $0 })) {
                    ForEach(model.devices) { Text("\($0.name) (\($0.model))" + ($0.connected ? "" : " – not connected")).tag($0.udid) }
                }
            }
            Button("Refresh") { model.loadPhone() }.disabled(model.loadingPhone)
        }
        Toggle("Also copy the game files to the phone", isOn: $model.options.pushRomfs)
        Text("Needed the first time and when the game version changes. It copies tens of GB over the cable (about 15 minutes for 25 GB), so the phone needs that much free space.")
            .font(.callout).foregroundStyle(.secondary)
    }

    private var iconRow: some View {
        HStack {
            Text("Home-screen icon")
            Spacer()
            Text(model.options.icon.map { URL(fileURLWithPath: $0).lastPathComponent } ?? "the game's own, or blank").foregroundStyle(.secondary)
            Button("Choose image…") { if let url = Pick.file("Choose a square JPEG or PNG for the icon") { model.options.icon = url.path } }
            if model.options.icon != nil { Button("Clear") { model.options.icon = nil } }
        }
    }
}

// MARK: 3. review

struct ReviewStep: View {
    @ObservedObject var model: BuildModel
    @EnvironmentObject var app: AppModel

    var body: some View {
        VStack(alignment: .leading, spacing: 16) {
            Text("Ready to build").font(.largeTitle.bold())
            GroupBox {
                VStack(alignment: .leading, spacing: 8) {
                    row("Game", URL(fileURLWithPath: model.options.input).lastPathComponent)
                    row("App name", model.displayName)
                    row("Output", model.iosSelected ? (model.options.install ? "Installed on your iPhone" : "An IPA file") : "A Mac app")
                    row("Saved in", model.options.out.map { URL(fileURLWithPath: $0).path } ?? "Applications")
                    if model.iosSelected && model.options.install {
                        row("Game files", model.options.pushRomfs ? "Copied to the phone" : "Not copied (already there)")
                    }
                }.frame(maxWidth: .infinity, alignment: .leading).padding(6)
            }
            GroupBox("Disk space") {
                VStack(alignment: .leading, spacing: 6) {
                    if let disk = model.disk { Text("\(formatBytes(disk.freeBytes)) free on this Mac.") }
                    Text(model.estimate.text).foregroundStyle(.secondary)
                    if !model.enoughSpace {
                        Label("There may not be enough room. Free some space first.", systemImage: "exclamationmark.triangle.fill").foregroundStyle(.red)
                        Button("See what is using space") { app.section = .storage }
                    }
                }.frame(maxWidth: .infinity, alignment: .leading).padding(6)
            }
            Label("Big games can take an hour or more. Keep your Mac on power; GameMaster stops it from sleeping while it builds.", systemImage: "clock")
                .foregroundStyle(.secondary)
            HStack {
                Button("Back") { model.backToOptions() }
                Spacer()
                Button("Start building") { model.start() }.keyboardShortcut(.defaultAction).controlSize(.large)
            }
        }
    }

    private func row(_ label: String, _ value: String) -> some View {
        HStack(alignment: .top) { Text(label).foregroundStyle(.secondary).frame(width: 110, alignment: .leading); Text(value) }
    }
}

// MARK: 4. running

struct RunningStep: View {
    @ObservedObject var model: BuildModel

    var body: some View {
        VStack(alignment: .leading, spacing: 16) {
            Text("Building \(model.displayName)").font(.largeTitle.bold())
            VStack(alignment: .leading, spacing: 6) {
                if let stage = model.currentStage {
                    Text("Step \(stage.index) of \(stage.total): \(stage.name)").font(.headline)
                } else {
                    Text(model.finishedStages.isEmpty ? "Starting…" : "Working…").font(.headline)
                }
                ProgressView(value: model.progress)
                HStack {
                    Text("\(Int(model.progress * 100))% of the whole build")
                    Spacer()
                    if let percent = model.currentStage?.percent { Text("this step: \(percent)%") }
                }
                .font(.caption).foregroundStyle(.secondary)
            }
            if !model.finishedStages.isEmpty {
                VStack(alignment: .leading, spacing: 4) {
                    ForEach(model.finishedStages, id: \.self) { Label($0, systemImage: "checkmark.circle.fill").foregroundStyle(.green) }
                }
            }
            Label("This can take a long time. You can leave this window; GameMaster keeps your Mac awake and will tell you when it is done.", systemImage: "clock")
                .foregroundStyle(.secondary)
            DisclosureGroup("Details") { LogView(lines: model.logLines) }
            HStack {
                Spacer()
                Button("Cancel", role: .destructive) { model.cancel() }
            }
        }
    }
}

// MARK: 5. finished

struct FinishedStep: View {
    @ObservedObject var model: BuildModel
    @EnvironmentObject var app: AppModel

    var body: some View {
        VStack(alignment: .leading, spacing: 16) {
            switch model.outcome {
            case .success?: success
            case .cancelled?:
                Label("Build cancelled", systemImage: "stop.circle").font(.largeTitle.bold())
                Text("Nothing was lost: if you build this game again, GameMaster picks up where it stopped.").foregroundStyle(.secondary)
                buttons
            case .failed(let error)?:
                Text("The build stopped").font(.largeTitle.bold())
                ErrorCard(error: error, logName: model.logName)
                buttons
            case nil:
                EmptyView()
            }
        }
    }

    @ViewBuilder private var success: some View {
        // The plaque: the game's icon with a green check on it, and "All done" underneath.
        VStack(spacing: 16) {
            ZStack(alignment: .bottomTrailing) {
                GameIconView(image: model.finishIcon, size: 172)
                Image(systemName: "checkmark.circle.fill")
                    .font(.system(size: 64))
                    .symbolRenderingMode(.palette)
                    .foregroundStyle(.white, Color.green)
                    .background(Circle().fill(Color.white).padding(8))
                    .shadow(color: .black.opacity(0.35), radius: 6, y: 3)
                    .offset(x: 18, y: 18)
            }
            .padding(.bottom, 10)
            Text("All done").font(.system(size: 40, weight: .bold, design: .rounded)).foregroundStyle(Color.green)
            Text(model.displayName).font(.title3).foregroundStyle(.secondary).multilineTextAlignment(.center)
        }
        .frame(maxWidth: .infinity)
        .padding(.vertical, 34)
        .padding(.horizontal, 20)
        .background(RoundedRectangle(cornerRadius: 26, style: .continuous)
            .fill(LinearGradient(colors: [Color.green.opacity(0.28), Color.green.opacity(0.08)], startPoint: .top, endPoint: .bottom)))
        .overlay(RoundedRectangle(cornerRadius: 26, style: .continuous).strokeBorder(Color.green.opacity(0.45), lineWidth: 1.5))

        // What happened, and what to do next.
        VStack(alignment: .leading, spacing: 10) {
            if model.installedOnPhone {
                Label("Installed on your iPhone. Open it from the home screen.", systemImage: "iphone.gen3")
                    .font(.headline)
                Label("The first time you start the game, it prepares its graphics (about 20 minutes). Keep the app open and the phone charging.",
                      systemImage: "clock")
                    .foregroundStyle(.secondary)
            } else if let url = model.resultURL {
                Label("\(url.lastPathComponent) is ready.", systemImage: "checkmark.circle").font(.headline)
                Button("Show in Finder") { app.reveal(url) }
            } else {
                Label("The build finished.", systemImage: "checkmark.circle").font(.headline)
            }
        }
        .frame(maxWidth: .infinity, alignment: .leading)

        if let folder = model.workFolder { CleanupCard(model: model, folder: folder) }
        if let message = model.cleanupMessage { Label(message, systemImage: "checkmark.circle").foregroundStyle(.secondary) }
        HStack {
            Button("Build another game") { model.reset() }.buttonStyle(.borderedProminent).controlSize(.large)
            Button("Open the log") { app.openLog(name: model.logName) }
        }
    }

    private var buttons: some View {
        HStack {
            Button("Back to options") { model.backToOptions() }
            Button("Start over") { model.reset() }
        }
    }
}

/// A game's icon the way it looks on a home screen: rounded, with a soft shadow. A plain game symbol when there is no image.
struct GameIconView: View {
    var image: NSImage?
    var size: CGFloat

    var body: some View {
        Group {
            if let image {
                Image(nsImage: image).resizable().interpolation(.high).scaledToFill()
            } else {
                ZStack {
                    LinearGradient(colors: [Color(red: 0.36, green: 0.30, blue: 0.95), Color(red: 0.10, green: 0.55, blue: 0.95)],
                                   startPoint: .topLeading, endPoint: .bottomTrailing)
                    Image(systemName: "gamecontroller.fill").font(.system(size: size * 0.46, weight: .semibold)).foregroundStyle(.white)
                }
            }
        }
        .frame(width: size, height: size)
        .clipShape(RoundedRectangle(cornerRadius: size * 0.225, style: .continuous))
        .shadow(color: .black.opacity(0.35), radius: 12, y: 6)
    }
}

/// After a build: keep the work files (a rebuild takes minutes) or clear them (frees the disk).
struct CleanupCard: View {
    @ObservedObject var model: BuildModel
    var folder: WorkFolder
    @State private var confirmDelete = false

    var body: some View {
        GroupBox("Work files: \(formatBytes(folder.bytes))") {
            VStack(alignment: .leading, spacing: 10) {
                Text("GameMaster kept the extracted game and its shaders, so building this game again takes minutes instead of hours. You can free the space now.")
                    .foregroundStyle(.secondary).fixedSize(horizontal: false, vertical: true)
                HStack {
                    Button("Keep them") { model.workFolder = nil }
                    Button("Clear the build output") { model.cleanUp(level: "cheap") }
                    Button("Open in Finder") { NSWorkspace.shared.open(URL(fileURLWithPath: folder.path, isDirectory: true)) }
                    Spacer()
                    Button("Delete everything") { confirmDelete = true }.buttonStyle(.borderedProminent).tint(.red)
                }
                Text("“Clear the build output” removes only what the next build recreates in minutes. “Delete everything” frees the most space; the next build of this game starts from scratch.")
                    .font(.caption).foregroundStyle(.secondary).fixedSize(horizontal: false, vertical: true)
            }.padding(6)
        }
        .confirmationDialog("Delete all work files of this game?", isPresented: $confirmDelete) {
            Button("Delete everything", role: .destructive) { model.cleanUp(level: "all") }
        } message: {
            Text("This removes \(formatBytes(folder.bytes)). Building this game again starts from scratch.")
        }
    }
}
