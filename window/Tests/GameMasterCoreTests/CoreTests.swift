import XCTest
@testable import GameMasterCore

final class EventTests: XCTestCase {
    func testLine() {
        XCTAssertEqual(GMEvent.parse(#"{"event": "line", "text": "hello"}"#), .line("hello"))
    }

    func testStageWithPercent() {
        let e = GMEvent.parse(#"{"event": "stage", "index": 3, "total": 6, "name": "shader split", "percent": 92, "done": false}"#)
        XCTAssertEqual(e, .stage(Stage(index: 3, total: 6, name: "shader split", percent: 92, done: false)))
    }

    func testStageWithNullPercent() {
        let e = GMEvent.parse(#"{"event": "stage", "index": 6, "total": 6, "name": "IPA pack", "percent": null, "done": false}"#)
        guard case .stage(let s) = e else { return XCTFail("not a stage") }
        XCTAssertNil(s.percent)
    }

    func testErrorAndDone() {
        XCTAssertEqual(GMEvent.parse(#"{"event": "error", "code": "missing_keys", "message": "need keys"}"#),
                       .error(code: "missing_keys", message: "need keys"))
        XCTAssertEqual(GMEvent.parse(#"{"event": "done", "code": 2}"#), .done(2))
    }

    func testDetect() {
        let e = GMEvent.parse(#"{"event": "detect", "kind": "switch2", "targets": {"default": ["mac"], "nx2apple": ["ios", "mac"]}}"#)
        XCTAssertEqual(e, .detect(kind: "switch2", targets: ["default": ["mac"], "nx2apple": ["ios", "mac"]]))
    }

    func testRequirement() {
        let e = GMEvent.parse(#"{"event": "requirement", "id": "xcode", "name": "Xcode", "ok": false, "detail": "not selected", "hint": "install it", "fixable": false, "optional": false}"#)
        XCTAssertEqual(e, .requirement(Requirement(id: "xcode", name: "Xcode", ok: false, detail: "not selected",
                                                   hint: "install it", fixable: false, optional: false)))
    }

    func testDevicesAndTeams() {
        let d = GMEvent.parse(#"{"event": "devices", "devices": [{"udid": "U1", "name": "Phone", "model": "iPhone", "os": "27", "connected": true, "paired": false}]}"#)
        XCTAssertEqual(d, .devices([Device(udid: "U1", name: "Phone", model: "iPhone", os: "27", connected: true, paired: false)]))
        let t = GMEvent.parse(#"{"event": "teams", "teams": [{"id": "ABCDE12345", "name": "Jo"}]}"#)
        XCTAssertEqual(t, .teams([Team(id: "ABCDE12345", name: "Jo")]))
    }

    func testDiskAndWorkFolders() {
        let d = GMEvent.parse(#"{"event": "disk", "path": "/a", "free_bytes": 625054949376, "total_bytes": 994610155520, "work_root": "/w", "work_bytes": 43689874941}"#)
        XCTAssertEqual(d, .disk(DiskInfo(path: "/a", freeBytes: 625054949376, totalBytes: 994610155520, workRoot: "/w", workBytes: 43689874941)))
        let w = GMEvent.parse(#"{"event": "work_folders", "root": "/w", "total_bytes": 100, "folders": [{"name": "G", "path": "/w/G", "bytes": 100}]}"#)
        XCTAssertEqual(w, .workFolders(root: "/w", totalBytes: 100, folders: [WorkFolder(name: "G", path: "/w/G", bytes: 100)]))
    }

    func testCleanupCleanedPlanDoctor() {
        XCTAssertEqual(GMEvent.parse(#"{"event": "cleanup", "choice": "cheap", "freed_bytes": 50}"#), .cleanup(choice: "cheap", freedBytes: 50))
        XCTAssertEqual(GMEvent.parse(#"{"event": "cleaned", "freed_bytes": 70, "folders": 1, "dry_run": false}"#),
                       .cleaned(freedBytes: 70, folders: 1, dryRun: false))
        XCTAssertEqual(GMEvent.parse(#"{"event": "plan", "steps": [{"argv": ["a", "b"], "cwd": "/x"}]}"#),
                       .plan([PlanStep(argv: ["a", "b"], cwd: "/x")]))
        XCTAssertEqual(GMEvent.parse(#"{"event": "doctor", "problems": [{"code": "low_disk", "message": "m"}]}"#),
                       .doctor([Problem(code: "low_disk", message: "m")]))
    }

    func testUnpacked() {
        let line = #"{"event": "unpacked", "folder": "/w/G/unpacked", "kind": "switch1", "input": "/w/G/input", "files": ["MP4B.nsp"], "emulator": true, "targets": {"default": ["ios", "mac"], "nx2apple": ["ios", "mac"]}}"#
        XCTAssertEqual(GMEvent.parse(line), .unpacked(Unpacked(
            folder: "/w/G/unpacked", kind: "switch1", input: "/w/G/input", files: ["MP4B.nsp"], emulator: true,
            targets: ["default": ["ios", "mac"], "nx2apple": ["ios", "mac"]], keys: nil)))
    }

    func testEarlierUnpacks() {
        let line = #"{"event": "earlier_unpacks", "folders": [{"name": "metroid", "path": "/p/metroid", "kind": "switch1", "bytes": 29100000000}]}"#
        XCTAssertEqual(GMEvent.parse(line), .earlierUnpacks([EarlierUnpack(name: "metroid", path: "/p/metroid", kind: "switch1", bytes: 29100000000)]))
        XCTAssertEqual(GMEvent.parse(#"{"event": "earlier_unpacks", "folders": []}"#), .earlierUnpacks([]))
    }

    func testUnpackedCarriesTheKeysPathWhenOneWasFound() {
        let line = #"{"event": "unpacked", "kind": "switch1", "input": "/i", "keys": "/w/G/unpacked/data/keys/prod.keys"}"#
        guard case .unpacked(let u) = GMEvent.parse(line) else { return XCTFail("not unpacked") }
        XCTAssertEqual(u.keys, "/w/G/unpacked/data/keys/prod.keys")
        guard case .unpacked(let none) = GMEvent.parse(#"{"event": "unpacked", "kind": "switch1", "keys": null}"#) else { return XCTFail() }
        XCTAssertNil(none.keys)
    }

    func testUnpackedWithMissingFieldsStillParses() {
        guard case .unpacked(let u) = GMEvent.parse(#"{"event": "unpacked", "kind": "windows"}"#) else { return XCTFail("not unpacked") }
        XCTAssertEqual(u.kind, "windows")
        XCTAssertEqual(u.files, [])
        XCTAssertFalse(u.emulator)
    }

    func testUnparseableAndUnknownBecomeUnknown() {
        XCTAssertEqual(GMEvent.parse("plain text"), .unknown("plain text"))
        XCTAssertEqual(GMEvent.parse(#"{"event": "from_the_future"}"#), .unknown(#"{"event": "from_the_future"}"#))
        XCTAssertEqual(GMEvent.parse(#"{"no_event": 1}"#), .unknown(#"{"no_event": 1}"#))
    }

    func testLineSplitterJoinsChunksAndFlushes() {
        var s = LineSplitter()
        XCTAssertEqual(s.feed(Data("one\ntw".utf8)), ["one"])
        XCTAssertEqual(s.feed(Data("o\nthree".utf8)), ["two"])
        XCTAssertEqual(s.flush(), ["three"])
        XCTAssertEqual(s.flush(), [])
    }

    func testLineSplitterKeepsMultibyteCharactersSplitAcrossChunks() {
        var s = LineSplitter()
        let bytes = Array("✓ done\n".utf8)
        XCTAssertEqual(s.feed(Data(bytes[0..<2])), [])
        XCTAssertEqual(s.feed(Data(bytes[2...])), ["✓ done"])
    }
}

final class StageProgressTests: XCTestCase {
    private func stage(_ i: Int, _ n: Int, _ p: Int?, done: Bool = false) -> Stage {
        Stage(index: i, total: n, name: "x", percent: p, done: done)
    }

    func testARunningStageWithoutAPercentSitsAtItsStart() {
        XCTAssertEqual(StageProgress.fraction(of: stage(2, 3, nil)), 1.0 / 3, accuracy: 0.0001)
    }

    func testAPercentMovesTheBarWithinTheStage() {
        XCTAssertEqual(StageProgress.fraction(of: stage(2, 3, 50)), 0.5, accuracy: 0.0001)
        XCTAssertEqual(StageProgress.fraction(of: stage(1, 4, 100)), 0.25, accuracy: 0.0001)
    }

    func testAFinishedStageCountsFully() {
        XCTAssertEqual(StageProgress.fraction(of: stage(2, 3, 100, done: true)), 2.0 / 3, accuracy: 0.0001)
        XCTAssertEqual(StageProgress.fraction(of: stage(3, 3, nil, done: true)), 1, accuracy: 0.0001)
    }

    func testNonsenseIsClamped() {
        XCTAssertEqual(StageProgress.fraction(of: stage(1, 0, 10)), 0)
        XCTAssertEqual(StageProgress.fraction(of: stage(1, 2, 400)), 0.5, accuracy: 0.0001)      // 400% is the end of step 1 of 2
        XCTAssertLessThanOrEqual(StageProgress.fraction(of: stage(9, 3, 100)), 1)
        XCTAssertGreaterThanOrEqual(StageProgress.fraction(of: stage(0, 3, -50)), 0)
    }
}

final class BuildOptionsTests: XCTestCase {
    func testMinimalMacBuild() {
        XCTAssertEqual(BuildOptions(input: "/g/x").arguments(),
                       ["build", "/g/x", "--target", "mac", "--json", "--cleanup", "keep"])
    }

    func testEveryOptionBecomesItsFlag() {
        var o = BuildOptions(input: "/g/game.nup")
        o.target = .ios
        o.name = "My Game"
        o.out = "/o"
        o.keys = "/k/prod.keys"
        o.engine = "nx2apple"
        o.icon = "/i.png"
        o.fallbackIcon = "/f.png"
        o.install = true
        o.team = "TEAM000001"
        o.device = "UDID"
        o.pushRomfs = true
        o.workDir = "/w"
        o.cleanup = .cheap
        o.dryRun = true
        XCTAssertEqual(o.arguments(), [
            "build", "/g/game.nup", "--target", "ios", "--json", "--cleanup", "cheap",
            "--name", "My Game", "--out", "/o", "--keys", "/k/prod.keys", "--engine", "nx2apple",
            "--icon", "/i.png", "--fallback-icon", "/f.png",
            "--install", "--team", "TEAM000001", "--device", "UDID", "--push-romfs",
            "--work-dir", "/w", "--dry-run"])
    }

    func testPhoneOptionsAreLeftOutWithoutInstall() {
        var o = BuildOptions(input: "/g/x")
        o.target = .ios
        o.team = "T"
        o.device = "D"
        o.pushRomfs = true
        XCTAssertFalse(o.arguments().contains("--team"))
        XCTAssertFalse(o.arguments().contains("--push-romfs"))
    }

    func testEmptyStringsAreLeftOut() {
        var o = BuildOptions(input: "/g/x")
        o.name = ""
        o.keys = ""
        XCTAssertFalse(o.arguments().contains("--name"))
        XCTAssertFalse(o.arguments().contains("--keys"))
    }

    func testRomfsAndShaderFlags() {
        var o = BuildOptions(input: "/g/x")
        o.target = .ios
        o.romfsSeparate = true
        o.shaderFiles = true
        XCTAssertTrue(o.arguments().joined(separator: " ").contains("--romfs separate"))
        XCTAssertTrue(o.arguments().contains("--shader-files"))
    }

    func testShortCommands() {
        XCTAssertEqual(Commands.detect("/x"), ["detect", "/x", "--json"])
        XCTAssertEqual(Commands.fix("homebrew"), ["setup", "--fix", "homebrew", "--json"])
        XCTAssertEqual(Commands.extract(input: "/r", name: "G"), ["extract", "/r", "--name", "G", "--json"])
        XCTAssertEqual(Commands.extract(input: "/r", name: "G", reuse: "/u"), ["extract", "/r", "--name", "G", "--json", "--reuse", "/u"])
        XCTAssertEqual(Commands.earlierUnpacks, ["earlier-unpacks", "--json"])
        XCTAssertEqual(Commands.disk(out: "/o"), ["disk", "--json", "--out", "/o"])
        XCTAssertEqual(Commands.clean(name: "G", level: "cheap"), ["clean", "--name", "G", "--level", "cheap", "--json"])
    }
}

final class ErrorCatalogTests: XCTestCase {
    func testEveryCodeInTheReadmeHasFriendlyText() throws {
        // …/window/Tests/GameMasterCoreTests/CoreTests.swift -> the repo's README.md
        var url = URL(fileURLWithPath: #filePath)
        for _ in 0..<4 { url.deleteLastPathComponent() }
        let readme = try String(contentsOf: url.appendingPathComponent("README.md"), encoding: .utf8)
        let start = try XCTUnwrap(readme.range(of: "Error codes:"))
        let paragraph = readme[start.upperBound...].components(separatedBy: "\n\n").first ?? ""
        let regex = try NSRegularExpression(pattern: "`([a-z_]+)`")
        let ns = paragraph as NSString
        let codes = regex.matches(in: paragraph, range: NSRange(location: 0, length: ns.length))
            .map { ns.substring(with: $0.range(at: 1)) }
        XCTAssertGreaterThan(codes.count, 20)
        for code in codes where code != "error" {          // "error" is the fallback, described as "anything else"
            XCTAssertTrue(ErrorCatalog.knownCodes.contains(code), "no friendly text for \(code)")
        }
    }

    func testEveryEntryIsComplete() {
        for code in ErrorCatalog.knownCodes {
            let f = ErrorCatalog.describe(code: code, message: "raw")
            XCTAssertFalse(f.title.isEmpty, code)
            XCTAssertFalse(f.explanation.isEmpty, code)
            if f.action == .none { XCTAssertNil(f.actionLabel, code) }                       // nothing to press
            if f.action != .none && f.action != .tryAgain { XCTAssertNotNil(f.actionLabel, code) }   // a button needs a label
        }
    }

    func testUnknownCodeShowsTheOriginalMessage() {
        let f = ErrorCatalog.describe(code: "brand_new", message: "something specific happened")
        XCTAssertEqual(f.explanation, "something specific happened")
        XCTAssertEqual(f.action, .openLog)
    }

    func testTheUnpackFlowHasFriendlyTexts() {
        for code in ["unpack_first", "not_a_repack", "unpacked_unknown", "windows_to_ios"] {
            XCTAssertTrue(ErrorCatalog.knownCodes.contains(code), code)
        }
        XCTAssertFalse(ErrorCatalog.knownCodes.contains("repack_to_ios"))      // renamed to windows_to_ios
    }

    func testGenericFailuresDoNotBlameXcode() {
        for code in ["unpack_failed", "build_stopped"] {
            let f = ErrorCatalog.describe(code: code, message: "")
            XCTAssertFalse(f.title.contains("Xcode"), code)
            XCTAssertFalse(f.explanation.contains("Xcode"), code)
        }
    }

    func testNoXcodeAccountPointsAtXcode() {
        XCTAssertEqual(ErrorCatalog.describe(code: "no_xcode_account", message: "").action, .openXcodeSettings)
    }
}

final class GameIconTests: XCTestCase {
    private func temp() throws -> URL {
        let dir = FileManager.default.temporaryDirectory.appendingPathComponent("gm-icon-\(UUID().uuidString)")
        try FileManager.default.createDirectory(at: dir, withIntermediateDirectories: true)
        return dir
    }

    private func touch(_ url: URL) throws {
        try FileManager.default.createDirectory(at: url.deletingLastPathComponent(), withIntermediateDirectories: true)
        try Data([0]).write(to: url)
    }

    func testTheImageTheUserChoseWins() throws {
        let dir = try temp()
        let chosen = dir.appendingPathComponent("mine.png")
        try touch(chosen)
        try touch(dir.appendingPathComponent("work/extract/v1/icon.jpg"))
        XCTAssertEqual(GameIcon.file(chosen: chosen.path, workFolder: dir.appendingPathComponent("work").path), chosen)
    }

    func testAMissingChoiceFallsBackToTheGamesOwnIcon() throws {
        let dir = try temp()
        let own = dir.appendingPathComponent("work/extract/v131072/icon.jpg")
        try touch(own)
        XCTAssertEqual(GameIcon.file(chosen: dir.appendingPathComponent("gone.png").path,
                                     workFolder: dir.appendingPathComponent("work").path), own)
        XCTAssertEqual(GameIcon.file(chosen: nil, workFolder: dir.appendingPathComponent("work").path), own)
    }

    func testNothingFoundGivesNil() throws {
        let dir = try temp()
        XCTAssertNil(GameIcon.file(chosen: nil, workFolder: nil))
        XCTAssertNil(GameIcon.file(chosen: "", workFolder: dir.path))
        XCTAssertNil(GameIcon.file(chosen: nil, workFolder: dir.appendingPathComponent("missing").path))
    }
}

final class WorkFolderTests: XCTestCase {
    func testFriendlyNameMatchesThePythonRule() {
        XCTAssertEqual(WorkFolders.friendlyName("Metroid Prime 4 - Beyond [FitGirl Repack]"), "Metroid Prime 4 - Beyond")
        XCTAssertEqual(WorkFolders.friendlyName("Some Game [DODI Repack]"), "Some Game")
        XCTAssertEqual(WorkFolders.friendlyName("Game [Deluxe Edition]"), "Game [Deluxe Edition]")
        XCTAssertEqual(WorkFolders.friendlyName("[FitGirl Repack]"), "[FitGirl Repack]")
        XCTAssertEqual(WorkFolders.friendlyName("plain"), "plain")
    }

    // The same cases as tests/test_cleanup.py, so the app and the CLI can never name a folder differently.
    func testSlugMatchesThePythonRule() {
        XCTAssertEqual(WorkFolders.slug("The Legend: Zelda/OoT"), "The-Legend-Zelda-OoT")
        XCTAssertEqual(WorkFolders.slug("Ocarina of Time"), "Ocarina-of-Time")
        XCTAssertEqual(WorkFolders.slug("///"), "game")
        XCTAssertEqual(WorkFolders.slug(""), "game")
        XCTAssertEqual(WorkFolders.slug("  My  Game!! "), "My-Game")
        XCTAssertEqual(WorkFolders.slug("keep_dots.and-dashes"), "keep_dots.and-dashes")
        XCTAssertEqual(WorkFolders.slug("Pokémon"), "Pok-mon")
        XCTAssertEqual(WorkFolders.slug("-lead"), "lead")
    }
}

final class RuntimeTests: XCTestCase {
    private func makeHome() throws -> URL {
        let dir = FileManager.default.temporaryDirectory.appendingPathComponent("gm-test-\(UUID().uuidString)")
        try FileManager.default.createDirectory(at: dir, withIntermediateDirectories: true)
        return dir
    }

    private func touchExecutable(_ url: URL) throws {
        try FileManager.default.createDirectory(at: url.deletingLastPathComponent(), withIntermediateDirectories: true)
        try "#!/bin/sh\n".write(to: url, atomically: true, encoding: .utf8)
        try FileManager.default.setAttributes([.posixPermissions: 0o755], ofItemAtPath: url.path)
    }

    func testHomeCanBeOverriddenForTesting() {
        XCTAssertEqual(Runtime.homeDirectory(environment: ["GAMEMASTER_HOME": "/tmp/h"]).path, "/tmp/h")
        XCTAssertEqual(Runtime.homeDirectory(environment: [:]), FileManager.default.homeDirectoryForCurrentUser)
        XCTAssertEqual(Runtime.homeDirectory(environment: ["GAMEMASTER_HOME": ""]), FileManager.default.homeDirectoryForCurrentUser)
    }

    func testNothingInstalledMeansNoRuntime() throws {
        let home = try makeHome()
        XCTAssertNil(Runtime.locate(home: home, environment: [:]))
    }

    func testManagedEnvironmentIsFoundFirstAfterTheOverride() throws {
        let home = try makeHome()
        let support = Runtime.supportDirectory(home: home)
        try touchExecutable(Runtime.venvDirectory(supportDir: support).appendingPathComponent("bin/gamemaster"))
        try touchExecutable(home.appendingPathComponent("venvs/gamemaster/bin/gamemaster"))
        let r = try XCTUnwrap(Runtime.locate(home: home, environment: [:]))
        XCTAssertEqual(r.source, .managed)
        let override = home.appendingPathComponent("elsewhere/gm")
        try touchExecutable(override)
        let o = try XCTUnwrap(Runtime.locate(home: home, environment: ["GAMEMASTER_CLI": override.path]))
        XCTAssertEqual(o.source, .override)
    }

    func testDeveloperFallback() throws {
        let home = try makeHome()
        try touchExecutable(home.appendingPathComponent("venvs/gamemaster/bin/gamemaster"))
        XCTAssertEqual(Runtime.locate(home: home, environment: [:])?.source, .developer)
    }

    func testEnvironmentGetsBrewOnPathAndManagedConfig() throws {
        let home = try makeHome()
        let support = Runtime.supportDirectory(home: home)
        let managed = Runtime(cli: URL(fileURLWithPath: "/x/gamemaster"), source: .managed, supportDir: support)
        let env = managed.environment(base: ["PATH": "/usr/bin:/custom"])
        let parts = env["PATH"]!.split(separator: ":").map(String.init)
        XCTAssertEqual(parts.first, support.appendingPathComponent("bin").path)
        XCTAssertTrue(parts.contains("/opt/homebrew/bin") && parts.contains("/custom"))
        XCTAssertEqual(parts.filter { $0 == "/usr/bin" }.count, 1)
        XCTAssertEqual(env["GAMEMASTER_CONFIG"], support.appendingPathComponent("config.toml").path)
        XCTAssertEqual(env["UV_PYTHON_INSTALL_DIR"], support.appendingPathComponent("python").path)
        let dev = Runtime(cli: URL(fileURLWithPath: "/x/gamemaster"), source: .developer, supportDir: support)
        XCTAssertNil(dev.environment(base: [:])["GAMEMASTER_CONFIG"])
        XCTAssertNil(dev.environment(base: [:])["UV_PYTHON_INSTALL_DIR"])
    }

    func testManagedConfigPointsAtApplicationSupport() {
        let text = Runtime.managedConfig(supportDir: URL(fileURLWithPath: "/h/Library/Application Support/GameMaster"),
                                         home: URL(fileURLWithPath: "/h"))
        XCTAssertTrue(text.contains(#"nx2apple_repo = "/h/Library/Application Support/GameMaster/backends/NX2Apple""#))
        XCTAssertTrue(text.contains(#"default_out = "/h/Applications""#))
    }
}

final class BootstrapTests: XCTestCase {
    private let support = URL(fileURLWithPath: "/h/Library/Application Support/GameMaster")
    private let source = URL(fileURLWithPath: "/app/Contents/Resources/gamemaster-src")

    func testWithoutUvItIsDownloadedAndChecked() {
        let plan = Bootstrap.plan(supportDir: support, bundledSource: source, uvOnPath: nil)
        XCTAssertEqual(plan.first?.executable, "/bin/mkdir")
        let check = plan.first { $0.title == "Checking the download" }
        XCTAssertTrue(check?.arguments.joined().contains(Bootstrap.uvSHA256) ?? false)
        XCTAssertEqual(Bootstrap.uvSHA256.count, 64)
        let uv = support.appendingPathComponent("bin/uv").path
        XCTAssertEqual(plan.first { $0.title.hasPrefix("Installing Python") }?.executable, uv)
    }

    func testAnExistingUvIsUsedAndNothingIsDownloaded() {
        let plan = Bootstrap.plan(supportDir: support, bundledSource: source, uvOnPath: "/opt/homebrew/bin/uv")
        XCTAssertFalse(plan.contains { $0.executable.hasSuffix("curl") })
        XCTAssertEqual(plan.first?.executable, "/opt/homebrew/bin/uv")
    }

    func testTheEnvironmentIsBuiltInOrderAndInstallsTheBundledSource() {
        let plan = Bootstrap.plan(supportDir: support, bundledSource: source, uvOnPath: "/u/uv")
        XCTAssertEqual(plan.map(\.title), ["Installing Python 3.14", "Creating GameMaster's environment",
                                           "Installing GameMaster", "Checking GameMaster"])
        let venv = support.appendingPathComponent("venv").path
        let own = ["UV_PYTHON_INSTALL_DIR": support.appendingPathComponent("python").path]
        XCTAssertEqual(plan[0].arguments, ["python", "install", "--no-bin", "3.14"])
        XCTAssertEqual(plan[0].environment, own)                 // the app's Python stays in the app's folder
        XCTAssertEqual(plan[1].environment, own)
        XCTAssertEqual(plan[1].arguments, ["venv", "--python", "3.14", "--allow-existing", venv])
        XCTAssertEqual(plan[2].arguments, ["pip", "install", "--python", venv + "/bin/python", "--reinstall", source.path])
        XCTAssertEqual(plan[3].executable, venv + "/bin/python")
    }

    func testExistingUVPrefersASystemOneUnlessIgnored() throws {
        let home = FileManager.default.temporaryDirectory.appendingPathComponent("gm-test-\(UUID().uuidString)")
        let support = Runtime.supportDirectory(home: home)
        XCTAssertNil(Bootstrap.existingUV(supportDir: support, environment: ["GAMEMASTER_IGNORE_SYSTEM_UV": "1"]))
        let own = support.appendingPathComponent("bin/uv")
        try FileManager.default.createDirectory(at: own.deletingLastPathComponent(), withIntermediateDirectories: true)
        try "#!/bin/sh\n".write(to: own, atomically: true, encoding: .utf8)
        try FileManager.default.setAttributes([.posixPermissions: 0o755], ofItemAtPath: own.path)
        XCTAssertEqual(Bootstrap.existingUV(supportDir: support, environment: ["GAMEMASTER_IGNORE_SYSTEM_UV": "1"]), own.path)
    }

    func testTheVersionMarker() throws {
        let home = FileManager.default.temporaryDirectory.appendingPathComponent("gm-test-\(UUID().uuidString)")
        let support = Runtime.supportDirectory(home: home)
        try FileManager.default.createDirectory(at: Runtime.venvDirectory(supportDir: support), withIntermediateDirectories: true)
        XCTAssertFalse(Bootstrap.isCurrent(supportDir: support, bundledVersion: "abc"))
        try Bootstrap.markCurrent(supportDir: support, bundledVersion: "abc")
        XCTAssertTrue(Bootstrap.isCurrent(supportDir: support, bundledVersion: "abc"))
        XCTAssertFalse(Bootstrap.isCurrent(supportDir: support, bundledVersion: "def"))
    }
}

final class RunnerTests: XCTestCase {
    private func script(_ body: String) throws -> URL {
        let url = FileManager.default.temporaryDirectory.appendingPathComponent("gm-script-\(UUID().uuidString).sh")
        try "#!/bin/sh\n\(body)\n".write(to: url, atomically: true, encoding: .utf8)
        try FileManager.default.setAttributes([.posixPermissions: 0o755], ofItemAtPath: url.path)
        return url
    }

    func testLinesInOrderThenExitCode() throws {
        let sh = try script("echo one; echo two 1>&2; printf last; exit 3")
        let done = expectation(description: "exit")
        let lock = NSLock()
        var lines: [String] = []
        var code: Int32 = -1
        let runner = ProcessRunner()
        try runner.start(executable: sh, arguments: [], environment: [:],
                         onLine: { lock.lock(); lines.append($0); lock.unlock() },
                         onExit: { c in lock.lock(); code = c; lock.unlock(); done.fulfill() })
        wait(for: [done], timeout: 10)
        XCTAssertEqual(lines, ["one", "two", "last"])
        XCTAssertEqual(code, 3)
    }

    func testASilentProgramStillReportsItsExit() throws {
        let done = expectation(description: "exit")
        var code: Int32 = -1
        try ProcessRunner().start(executable: URL(fileURLWithPath: "/usr/bin/true"), arguments: [], environment: [:],
                                  onLine: { _ in }, onExit: { code = $0; done.fulfill() })
        wait(for: [done], timeout: 10)
        XCTAssertEqual(code, 0)
    }

    func testExitIsReportedWhileTheMainThreadSpinsTheRunLoopOnly() throws {
        // What the headless bootstrap does: no XCTest expectation, just a polled flag and the run loop.
        final class Flag { var done = false; var code: Int32 = -1 }
        let flag = Flag()
        try ProcessRunner().start(executable: URL(fileURLWithPath: "/bin/mkdir"), arguments: ["-p", NSTemporaryDirectory() + "gm-\(UUID().uuidString)"],
                                  environment: [:], onLine: { _ in }, onExit: { flag.code = $0; flag.done = true })
        let deadline = Date().addingTimeInterval(10)
        while !flag.done && Date() < deadline { RunLoop.current.run(mode: .default, before: Date().addingTimeInterval(0.05)) }
        XCTAssertTrue(flag.done, "the exit was never reported")
        XCTAssertEqual(flag.code, 0)
    }

    func testALingeringGrandchildDoesNotBlockTheExit() throws {
        // The shell exits at once but leaves a background sleep holding the output pipe open.
        let sh = try script("echo hello; sleep 30 &\nexit 0")
        let done = expectation(description: "exit")
        var lines: [String] = []
        let lock = NSLock()
        let t0 = Date()
        try ProcessRunner().start(executable: sh, arguments: [], environment: [:],
                                  onLine: { lock.lock(); lines.append($0); lock.unlock() }, onExit: { _ in done.fulfill() })
        wait(for: [done], timeout: 10)
        XCTAssertLessThan(Date().timeIntervalSince(t0), 8)
        XCTAssertEqual(lines, ["hello"])
    }

    func testCancelStopsALongRun() throws {
        let sh = try script("echo started; exec sleep 30")
        let started = expectation(description: "started")
        let done = expectation(description: "exit")
        let runner = ProcessRunner()
        try runner.start(executable: sh, arguments: [], environment: [:],
                         onLine: { if $0 == "started" { started.fulfill() } },
                         onExit: { _ in done.fulfill() })
        wait(for: [started], timeout: 10)
        let t0 = Date()
        runner.cancel()
        wait(for: [done], timeout: 10)
        XCTAssertLessThan(Date().timeIntervalSince(t0), 5)
        XCTAssertTrue(runner.wasCancelled)
    }

    func testCLIRunnerTurnsJSONLinesIntoEvents() async throws {
        let cli = try script(#"""
        echo '{"event": "stage", "index": 1, "total": 2, "name": "unpack", "percent": 10, "done": false}'
        echo 'a plain line'
        echo '{"event": "done", "code": 0}'
        """#)
        let runtime = Runtime(cli: cli, source: .override, supportDir: FileManager.default.temporaryDirectory)
        let (events, code) = try await CLIRunner(runtime: runtime).collect(["whatever"])
        XCTAssertEqual(code, 0)
        XCTAssertEqual(events, [.stage(Stage(index: 1, total: 2, name: "unpack", percent: 10, done: false)),
                                .line("a plain line"), .done(0)])
    }

    func testStartingAMissingProgramThrows() {
        let runner = ProcessRunner()
        XCTAssertThrowsError(try runner.start(executable: URL(fileURLWithPath: "/no/such/program"), arguments: [],
                                              environment: [:], onLine: { _ in }, onExit: { _ in }))
    }
}
