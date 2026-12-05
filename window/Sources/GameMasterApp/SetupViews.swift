import SwiftUI
import GameMasterCore

struct SetupView: View {
    @EnvironmentObject var app: AppModel

    private var required: [Requirement] { app.requirements.filter { !$0.optional } }
    private var optional: [Requirement] { app.requirements.filter { $0.optional } }

    var body: some View {
        ScrollView {
            VStack(alignment: .leading, spacing: 16) {
                HStack {
                    Text("Setup").font(.largeTitle.bold())
                    Spacer()
                    if app.checkingSetup { ProgressView().controlSize(.small) }
                    Button("Check again") { app.checkSetup() }.disabled(app.checkingSetup || app.fixing != nil)
                }
                summary
                if let error = app.fixError { ErrorCard(error: error, logName: nil) }
                GroupBox("Needed for every game") {
                    VStack(alignment: .leading, spacing: 12) { ForEach(required) { RequirementRow(requirement: $0) } }
                        .frame(maxWidth: .infinity, alignment: .leading).padding(6)
                }
                if !optional.isEmpty {
                    GroupBox("Only for some games") {
                        VStack(alignment: .leading, spacing: 12) { ForEach(optional) { RequirementRow(requirement: $0) } }
                            .frame(maxWidth: .infinity, alignment: .leading).padding(6)
                    }
                }
                GroupBox("For putting a game on your iPhone") {
                    VStack(alignment: .leading, spacing: 8) {
                        Text("Xcode signs the app with your Apple ID (a free Apple ID works). GameMaster can't see whether you have added it, so check once:")
                        Text("1. Open Xcode.   2. Choose Xcode > Settings > Accounts.   3. Press + and sign in with your Apple ID.")
                            .foregroundStyle(.secondary)
                        Button("Open Xcode") { app.openXcode() }
                    }
                    .frame(maxWidth: .infinity, alignment: .leading).padding(6)
                }
                if app.fixing != nil || !app.fixLog.isEmpty {
                    DisclosureGroup("What GameMaster is doing", isExpanded: .constant(app.fixing != nil)) { LogView(lines: app.fixLog) }
                }
            }
            .padding(24)
        }
    }

    @ViewBuilder private var summary: some View {
        if app.requirements.isEmpty {
            Text("Checking your Mac…").foregroundStyle(.secondary)
        } else if app.setupComplete {
            Label("Everything GameMaster needs is ready.", systemImage: "checkmark.circle.fill").foregroundStyle(.green)
        } else {
            Label("\(app.requiredMissing.count) thing(s) still to do before you can build.", systemImage: "exclamationmark.circle.fill")
                .foregroundStyle(.orange)
        }
    }
}

struct RequirementRow: View {
    @EnvironmentObject var app: AppModel
    var requirement: Requirement

    var body: some View {
        HStack(alignment: .top, spacing: 10) {
            Image(systemName: requirement.ok ? "checkmark.circle.fill" : "circle.dashed")
                .foregroundStyle(requirement.ok ? .green : .orange).font(.title3)
            VStack(alignment: .leading, spacing: 3) {
                Text(requirement.name).font(.headline)
                Text(Plain.explanation(for: requirement)).foregroundStyle(.secondary).fixedSize(horizontal: false, vertical: true)
                if !requirement.ok { help }
            }
            Spacer()
            if !requirement.ok { action }
        }
    }

    @ViewBuilder private var help: some View {
        switch requirement.id {
        case "homebrew":
            Text("Homebrew asks for your Mac password, so it installs in Terminal. Press the button, paste (⌘V) in Terminal, press Return, and when it finishes come back and press Check again.")
                .font(.callout)
        case "xcode":
            Text("Install the full Xcode from the Apple Developer site (it is large), open it once to accept the licence, then press Check again.")
                .font(.callout)
        default:
            if !requirement.fixable && !requirement.hint.isEmpty { Text(requirement.hint).font(.callout) }
        }
    }

    @ViewBuilder private var action: some View {
        if app.fixing == requirement.id {
            ProgressView().controlSize(.small)
        } else {
            switch requirement.id {
            case "homebrew": Button("Install in Terminal") { app.installHomebrewInTerminal() }
            case "xcode": Button("Get Xcode") { app.openURL("https://developer.apple.com/download/all/") }
            default: if requirement.fixable { Button("Fix") { app.fix(requirement) }.disabled(app.fixing != nil) }
            }
        }
    }
}

/// Plain-language descriptions of what each requirement is for.
enum Plain {
    static func explanation(for r: Requirement) -> String {
        switch r.id {
        case "homebrew": return "The tool that installs the small programs GameMaster uses."
        case "xcode": return "Apple's developer tool. It builds the apps and puts them on your iPhone."
        case "metal-toolchain": return "A graphics part of Xcode that Switch games need."
        case "homebrew-packages": return "A handful of small programs for unpacking games and talking to your iPhone."
        case "python-3-14": return "The language GameMaster and one of its helpers run on."
        case "python-3-15": return "Only for turning Switch 2 games into Mac apps with the MacNativeGames helper."
        case "mac-game-porter-repo": return "The helper that turns Windows game installers into Mac apps."
        case "nx2apple-repo": return "The helper that turns Switch games into Mac and iPhone apps."
        case "nx2apple-engine": return "The part of that helper that does the conversion (about 80 MB)."
        case "macnativegames-repo": return "A second helper for Switch 2 games on the Mac."
        default: return r.detail
        }
    }
}
