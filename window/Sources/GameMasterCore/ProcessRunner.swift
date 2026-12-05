import Foundation

/// Runs one program, hands back its output a line at a time (stdout and stderr together) and its exit code.
/// `cancel()` sends SIGINT, which the gamemaster CLI answers by stopping its child processes cleanly.
public final class ProcessRunner {
    private var process: Process?
    private let lock = NSLock()
    private var splitter = LineSplitter()
    private var cancelled = false

    public init() {}

    public var isRunning: Bool {
        lock.lock(); defer { lock.unlock() }
        return process?.isRunning ?? false
    }

    public var wasCancelled: Bool {
        lock.lock(); defer { lock.unlock() }
        return cancelled
    }

    /// `onLine` and `onExit` are called on background threads, one line at a time and in order; `onExit` comes last.
    public func start(executable: URL, arguments: [String], environment: [String: String],
                      currentDirectory: URL? = nil,
                      onLine: @escaping (String) -> Void,
                      onExit: @escaping (Int32) -> Void) throws {
        let p = Process()
        p.executableURL = executable
        p.arguments = arguments
        p.environment = environment
        p.currentDirectoryURL = currentDirectory
        let pipe = Pipe()
        p.standardOutput = pipe
        p.standardError = pipe
        p.standardInput = FileHandle.nullDevice

        func deliver(_ lines: [String]) { lines.forEach(onLine) }
        pipe.fileHandleForReading.readabilityHandler = { [weak self] handle in
            let data = handle.availableData
            guard !data.isEmpty, let self else { return }
            self.lock.lock()
            let lines = self.splitter.feed(data)
            self.lock.unlock()
            deliver(lines)
        }
        p.terminationHandler = { [weak self] proc in
            guard let self else { return }
            pipe.fileHandleForReading.readabilityHandler = nil
            let rest = pipe.fileHandleForReading.readDataToEndOfFile()
            self.lock.lock()
            var lines = self.splitter.feed(rest)
            lines += self.splitter.flush()
            self.lock.unlock()
            deliver(lines)
            onExit(proc.terminationStatus)
        }
        lock.lock()
        splitter = LineSplitter()
        cancelled = false
        process = p
        lock.unlock()
        try p.run()
    }

    public func cancel() {
        lock.lock()
        cancelled = true
        let p = process
        lock.unlock()
        if let p, p.isRunning { p.interrupt() }
    }
}

/// Runs `gamemaster` and turns its `--json` output into events.
public final class CLIRunner {
    public let runtime: Runtime
    private let runner = ProcessRunner()

    public init(runtime: Runtime) {
        self.runtime = runtime
    }

    public var isRunning: Bool { runner.isRunning }
    public var wasCancelled: Bool { runner.wasCancelled }

    public func start(_ arguments: [String],
                      baseEnvironment: [String: String] = ProcessInfo.processInfo.environment,
                      onEvent: @escaping (GMEvent) -> Void,
                      onExit: @escaping (Int32) -> Void) throws {
        try runner.start(executable: runtime.cli, arguments: arguments,
                         environment: runtime.environment(base: baseEnvironment),
                         onLine: { line in
                             let event = GMEvent.parse(line)
                             if case .unknown(let text) = event { onEvent(.line(text)) } else { onEvent(event) }
                         },
                         onExit: onExit)
    }

    public func cancel() { runner.cancel() }

    /// Runs a short command to the end and returns every event (for detect, setup, devices and the like).
    public func collect(_ arguments: [String],
                        baseEnvironment: [String: String] = ProcessInfo.processInfo.environment) async throws -> (events: [GMEvent], code: Int32) {
        try await withCheckedThrowingContinuation { continuation in
            let box = EventBox()
            do {
                try start(arguments, baseEnvironment: baseEnvironment,
                          onEvent: { box.add($0) },
                          onExit: { code in continuation.resume(returning: (box.all, code)) })
            } catch {
                continuation.resume(throwing: error)
            }
        }
    }
}

private final class EventBox {
    private let lock = NSLock()
    private var events: [GMEvent] = []
    func add(_ e: GMEvent) { lock.lock(); events.append(e); lock.unlock() }
    var all: [GMEvent] { lock.lock(); defer { lock.unlock() }; return events }
}
