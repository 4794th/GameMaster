import SwiftUI
import GameMasterCore

struct RootView: View {
    @EnvironmentObject var app: AppModel

    var body: some View {
        Group {
            if app.bootstrap == .ready { MainView() } else { BootstrapView() }
        }
        .frame(minWidth: 860, minHeight: 600)
        .sheet(isPresented: $app.showWelcome) { WelcomeView() }
        .onAppear { app.start() }
    }
}

struct MainView: View {
    @EnvironmentObject var app: AppModel

    var body: some View {
        NavigationSplitView {
            List(selection: $app.section) {
                Label("Build a game", systemImage: "hammer").tag(Section.build)
                Label("Setup", systemImage: "checklist")
                    .badge(app.requiredMissing.count)
                    .tag(Section.setup)
                Label("Storage", systemImage: "internaldrive").tag(Section.storage)
            }
            .navigationSplitViewColumnWidth(min: 180, ideal: 200)
        } detail: {
            switch app.section {
            case .build: BuildView()
            case .setup: SetupView()
            case .storage: StorageView()
            }
        }
    }
}

struct WelcomeView: View {
    @EnvironmentObject var app: AppModel

    var body: some View {
        VStack(alignment: .leading, spacing: 14) {
            Text("Welcome to GameMaster").font(.largeTitle.bold())
            Text("GameMaster turns games you own into apps you can play on your Mac or iPhone. Pick a Windows game installer, or a Switch game you dumped from your own console, press Start, and it does the rest.")
            Label("Use it only with games you own.", systemImage: "checkmark.shield")
            Label("Big games take a long time (an hour or more) and a lot of disk space while they build. GameMaster shows you the progress and lets you clear the space afterwards.", systemImage: "clock")
            Label("This app is not signed by Apple. If your Mac refused to open it, right-click the app, choose Open, then Open again. You only do this once.", systemImage: "lock.open")
            Label("First there is a short setup: GameMaster checks that your Mac has what it needs and helps you add whatever is missing.", systemImage: "checklist")
            HStack {
                Spacer()
                Button("Get started") { app.dismissWelcome() }.keyboardShortcut(.defaultAction)
            }
        }
        .padding(28)
        .frame(width: 560)
    }
}

/// Shown until the app's own Python environment exists.
struct BootstrapView: View {
    @EnvironmentObject var app: AppModel

    var body: some View {
        VStack(spacing: 16) {
            switch app.bootstrap {
            case .checking:
                ProgressView("Starting…")
            case .needed(let update):
                Image(systemName: "shippingbox").font(.system(size: 40))
                Text(update ? "GameMaster needs to update itself" : "GameMaster needs to prepare itself").font(.title2.bold())
                Text("This happens once, takes a minute or two, and needs an internet connection. It installs GameMaster's own copy of Python, so nothing else on your Mac is touched.")
                    .multilineTextAlignment(.center).frame(maxWidth: 460)
                Button("Prepare GameMaster") { app.installEnvironment() }
                    .keyboardShortcut(.defaultAction).controlSize(.large)
            case .running(let title, let step, let total):
                ProgressView(value: Double(step - 1), total: Double(total))
                    .frame(maxWidth: 360)
                Text("Step \(step) of \(total): \(title)").font(.headline)
                DisclosureGroup("Details") { LogView(lines: app.bootstrapLog) }.frame(maxWidth: 560)
            case .failed(let message):
                Image(systemName: "exclamationmark.triangle").font(.system(size: 40)).foregroundStyle(.orange)
                Text("Preparing GameMaster did not work").font(.title2.bold())
                Text("Check your internet connection and try again.").foregroundStyle(.secondary)
                ScrollView { Text(message).font(.system(.caption, design: .monospaced)).textSelection(.enabled) }
                    .frame(maxWidth: 560, maxHeight: 140)
                Button("Try again") { app.installEnvironment() }
            case .unavailable:
                Image(systemName: "wrench.and.screwdriver").font(.system(size: 40))
                Text("Development build").font(.title2.bold())
                Text("This copy of the app has no bundled GameMaster. Set GAMEMASTER_CLI to the path of the gamemaster command, or build the app with window/build.sh.")
                    .multilineTextAlignment(.center).frame(maxWidth: 460)
            case .ready:
                EmptyView()
            }
        }
        .padding(32)
        .frame(maxWidth: .infinity, maxHeight: .infinity)
    }
}

struct LogView: View {
    var lines: [String]

    var body: some View {
        ScrollViewReader { proxy in
            ScrollView {
                Text(lines.suffix(400).joined(separator: "\n"))
                    .font(.system(.caption, design: .monospaced))
                    .frame(maxWidth: .infinity, alignment: .leading)
                    .textSelection(.enabled)
                Color.clear.frame(height: 1).id("end")
            }
            .frame(height: 160)
            .background(Color(nsColor: .textBackgroundColor))
            .onChange(of: lines.count) { _ in proxy.scrollTo("end") }
        }
    }
}

/// An error in words, with the one button that fixes it.
struct ErrorCard: View {
    @EnvironmentObject var app: AppModel
    var error: FriendlyError
    var logName: String?

    var body: some View {
        VStack(alignment: .leading, spacing: 10) {
            Label(error.title, systemImage: "exclamationmark.triangle.fill").font(.title3.bold()).foregroundStyle(.orange)
            Text(error.explanation).fixedSize(horizontal: false, vertical: true)
            HStack {
                if let label = error.actionLabel {
                    Button(label) { app.perform(error.action, logName: logName) }
                }
                if error.action != .openLog { Button("Open the log") { app.openLog(name: logName) } }   // not twice
            }
        }
        .padding()
        .frame(maxWidth: .infinity, alignment: .leading)
        .background(RoundedRectangle(cornerRadius: 10).fill(Color.orange.opacity(0.12)))
    }
}
