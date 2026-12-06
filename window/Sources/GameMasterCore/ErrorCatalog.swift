import Foundation

/// What a button on an error page can do.
public enum ErrorAction: Equatable {
    case none
    case openXcodeSettings          // Xcode > Settings > Accounts
    case getXcode                   // the Apple Developer downloads page
    case openSetup                  // the setup checklist
    case chooseOtherFolder
    case openStorage
    case openLog
    case tryAgain
}

public struct FriendlyError: Equatable {
    public var title: String
    public var explanation: String
    public var actionLabel: String?
    public var action: ErrorAction

    public init(title: String, explanation: String, actionLabel: String?, action: ErrorAction) {
        self.title = title
        self.explanation = explanation
        self.actionLabel = actionLabel
        self.action = action
    }
}

/// Plain-language text for each stable error code the CLI can report (the list is in the README).
public enum ErrorCatalog {
    public static let knownCodes: [String] = table.keys.sorted()

    private static func e(_ title: String, _ text: String, _ label: String? = nil, _ action: ErrorAction = .none) -> FriendlyError {
        FriendlyError(title: title, explanation: text, actionLabel: label, action: action)
    }

    private static let table: [String: FriendlyError] = [
        "backend_missing": e("A building tool is missing", "GameMaster needs one of its helper tools, and it is not installed yet. The setup checklist can download it.", "Open setup", .openSetup),
        "icloud_output": e("That folder syncs with iCloud", "Apps built in Desktop, Documents or iCloud Drive can end up damaged. Pick a different folder, such as Applications.", "Choose another folder", .chooseOtherFolder),
        "low_disk": e("Not enough free space", "There is not enough room on this disk for the build. Free some space, or look at what GameMaster's own files take.", "See storage", .openStorage),
        "no_metal": e("A graphics tool is missing", "Xcode's Metal toolchain is needed to build Switch games. The setup checklist can download it.", "Open setup", .openSetup),
        "stale_staging": e("A half-finished build is in the way", "An earlier build stopped part-way and left a folder ending in .app.ready next to your output. Delete that folder in Finder, then try again.", nil, .tryAgain),
        "input_unrecognised": e("GameMaster can't tell what this is", "Choose a Windows repack folder (with setup.exe and .bin files), a Switch dump (.nsp or .xci), or a Switch 2 file (.nup). A folder mixing different kinds will not work.", "Choose again", .tryAgain),
        "windows_to_ios": e("Windows games can't go on an iPhone", "Windows games need Wine to run, and iPhones can't run it. Build this one for the Mac instead.", nil, .none),
        "unpack_first": e("This repack has to be unpacked first", "A repack is a compressed package. GameMaster unpacks it, then you choose what to make from what is inside.", nil, .tryAgain),
        "not_a_repack": e("That isn't a repack", "Unpacking is only for repacks (a folder with setup.exe and .bin files). Choose the game directly instead.", nil, .none),
        "reuse_missing": e("That folder can't be found", "The earlier unpack you chose is gone or was moved. Choose it again.", nil, .none),
        "reuse_unknown": e("Nothing GameMaster can build in that folder", "It holds no Switch game file (.nsp, .xci, .nup) and no Windows game GameMaster recognises. Choose the folder that has the game in it.", nil, .none),
        "reuse_cross_volume": e("That folder is on a different disk", "GameMaster reuses an earlier unpack by linking it, which only works on the same disk. Copy the folder to this Mac's main disk first, or unpack the repack again.", nil, .none),
        "reuse_link_failed": e("Could not reuse that folder", "GameMaster could not link the files. Check the folder's permissions, or unpack the repack again.", "Open the log", .openLog),
        "unpack_failed": e("The repack could not be unpacked", "The unpack stopped with an error. The log has the details. A common cause is a repack that did not finish downloading: check that every .bin file is complete (the MD5 folder and the 'Verify BIN files' script in the repack help), then try again.", "Open the log", .openLog),
        "build_stopped": e("The build stopped", "One of GameMaster's helper tools stopped with an error. The log has the details.", "Open the log", .openLog),
        "unpacked_unknown": e("Nothing GameMaster can build was inside", "The repack unpacked, but it holds no Switch game file (.nsp, .xci, .nup) and no Windows game that GameMaster recognises.", "Open the log", .openLog),
        "target_unavailable": e("That output isn't available for this game", "This kind of game can't be built for the output you picked with the chosen engine. Try the other output, or the NX2Apple engine.", nil, .none),
        "missing_keys": e("Your Switch keys are needed", "Switch 1 games are encrypted. Choose your prod.keys file (dumped from your own console) in the options.", nil, .none),
        "ios_only_option": e("An iPhone-only option was chosen for a Mac build", "Icons, game-file copying and install-to-phone only apply to iPhone builds. Turn them off or choose iPhone.", nil, .none),
        "icon_missing": e("The icon file can't be found", "The image you chose for the icon is gone or was moved. Choose it again.", nil, .none),
        "missing_team": e("Your Apple team is needed", "Installing on a phone needs the Apple team that signs the app. Choose it in the iPhone options.", nil, .none),
        "needs_install": e("Phone options without installing", "A team, phone or game-file copy only makes sense when installing on the phone. Turn on 'Install on my iPhone'.", nil, .none),
        "work_dir_unsupported": e("That build folder can't be used here", "A custom build folder only applies to iPhone builds made with NX2Apple.", nil, .none),
        "no_xcode_account": e("Xcode needs your Apple ID", "To put the app on your iPhone, Xcode has to sign it with your Apple ID (a free one works). Open Xcode, go to Settings > Accounts, add your Apple ID, then try again.", "Open Xcode", .openXcodeSettings),
        "phone_not_found": e("No iPhone found", "Plug the phone in with a cable, unlock it, and tap Trust if it asks. Then try again.", nil, .tryAgain),
        "several_phones": e("More than one phone is connected", "Choose which phone to install on in the iPhone options.", nil, .none),
        "build_failed": e("Xcode could not build the app", "The build stopped with an error. The log has the details.", "Open the log", .openLog),
        "install_failed": e("The phone did not accept the app", "Check that the phone is unlocked and that you tapped Trust. If the phone is nearly full, free some space. Then try again.", nil, .tryAgain),
        "push_failed": e("Copying the game files stopped", "The copy to the phone did not finish. Keep the phone unlocked and plugged in, and make sure it has enough free space, then run it again. A half copy is never used.", nil, .tryAgain),
        "romfs_missing": e("The game files weren't found", "The build did not produce the game files that get copied to the phone. Run the build again.", "Open the log", .openLog),
        "xcode_project": e("The Xcode project looks wrong", "GameMaster could not read the project it prepared. Run the build again; if it keeps happening, open the log.", "Open the log", .openLog),
        "unknown_requirement": e("Unknown setup step", "That setup item does not exist. Reopen the setup checklist.", "Open setup", .openSetup),
        "needs_user": e("This step needs you", "GameMaster can't do this one automatically. Follow the steps shown in the setup checklist.", "Open setup", .openSetup),
        "unknown_work_folder": e("No such work folder", "That folder is not one GameMaster made. It may already be deleted.", "See storage", .openStorage),
        "not_ours": e("GameMaster won't delete that", "Only folders GameMaster created are ever deleted, and this one is not.", nil, .none),
        "bad_level": e("Unknown cleanup choice", "That cleanup option does not exist.", nil, .none),
        "interactive_in_json": e("Internal error", "The app asked for something that needs a question. Please report this.", "Open the log", .openLog),
    ]

    /// Friendly text for a code; anything unknown still gets a readable page that shows the original message.
    public static func describe(code: String, message: String) -> FriendlyError {
        table[code] ?? e("Something went wrong", message.isEmpty ? "The build stopped. The log has the details." : message, "Open the log", .openLog)
    }
}
