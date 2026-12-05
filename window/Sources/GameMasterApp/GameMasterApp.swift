import SwiftUI
import GameMasterCore

@main
enum Entry {
    static func main() {
        if let code = Headless.run(CommandLine.arguments) { exit(code) }
        GameMasterApp.main()
    }
}

struct GameMasterApp: App {
    @StateObject private var model = AppModel()

    var body: some Scene {
        WindowGroup("GameMaster") {
            RootView()
                .environmentObject(model)
        }
        .windowResizability(.contentMinSize)
    }
}

enum Pick {
    static func file(_ message: String) -> URL? {
        let panel = NSOpenPanel()
        panel.message = message
        panel.canChooseFiles = true
        panel.canChooseDirectories = false
        return panel.runModal() == .OK ? panel.url : nil
    }

    static func folder(_ message: String) -> URL? {
        let panel = NSOpenPanel()
        panel.message = message
        panel.canChooseFiles = false
        panel.canChooseDirectories = true
        panel.canCreateDirectories = true
        return panel.runModal() == .OK ? panel.url : nil
    }
}
