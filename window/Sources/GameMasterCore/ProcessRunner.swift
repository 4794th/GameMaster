import Foundation

/// Runs one program, hands back its output a line at a time (stdout and stderr together) and its exit code.
/// `cancel()` sends SIGINT, which the gamemaster CLI answers by stopping its child processes cleanly.
public final class ProcessRunner {
    private var process: Process?
    private let lock = NSLock()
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

    /// Output has to be fully read before the exit is reported, but a program that left a child holding the pipe
    /// open must not block us forever: after the program exits we wait at most this long for the pipe to close.
    static let pipeGrace: TimeInterval = 2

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

        let state = RunState(onLine: onLine, onExit: onExit)
        pipe.fileHandleForReading.readabilityHandler = { handle in
            let data = handle.availableData
            if data.isEmpty {                       // end of output: every writer has closed the pipe
                handle.readabilityHandler = nil
                state.outputEnded()
            } else {
                state.feed(data)
            }
        }
        p.terminationHandler = { proc in
            state.exited(status: proc.terminationStatus)
            DispatchQueue.global().asyncAfter(deadline: .now() + ProcessRunner.pipeGrace) {
                pipe.fileHandleForReading.readabilityHandler = nil
                state.forceFinish()
            }
        }
        lock.lock()
        cancelled = false
        process = p
        lock.unlock()
        try p.run()
        // Our own copy of the write end must be closed, or the pipe never reaches end-of-file.
        try? pipe.fileHandleForWriting.close()
    }

    public func cancel() {
        lock.lock()
        cancelled = true
        let p = process
        lock.unlock()
        if let p, p.isRunning { p.interrupt() }
    }
}

/// The three things that must all happen before the exit is reported, in a thread-safe box.
private final class RunState {
    private let lock = NSLock()
    private var splitter = LineSplitter()
    private var exitStatus: Int32?
    private var ended = false
    private var finished = false
    private let onLine: (String) -> Void
    private let onExit: (Int32) -> Void

    init(onLine: @escaping (String) -> Void, onExit: @escaping (Int32) -> Void) {
        self.onLine = onLine
        self.onExit = onExit
    }

    func feed(_ data: Data) {
        lock.lock()
        let lines = finished ? [] : splitter.feed(data)
        lock.unlock()
        lines.forEach(onLine)
    }

    func outputEnded() {
        lock.lock(); ended = true; lock.unlock()
        finishIfReady(force: false)
    }

    func exited(status: Int32) {
        lock.lock(); exitStatus = status; lock.unlock()
        finishIfReady(force: false)
    }

    func forceFinish() { finishIfReady(force: true) }

    private func finishIfReady(force: Bool) {
        lock.lock()
        guard !finished, let status = exitStatus, ended || force else { lock.unlock(); return }
        finished = true
        let rest = splitter.flush()
        lock.unlock()
        rest.forEach(onLine)
        onExit(status)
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
