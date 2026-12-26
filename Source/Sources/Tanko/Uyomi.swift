import AppKit

/// Uyomi, the pop-up dictionary, run in the background without its windows: it reads the text of the pages and looks
/// words up in the dictionaries, settings and Anki deck it already has. See Resources/uyomi_helper.py.
@MainActor
final class Uyomi: ObservableObject {
    static let shared = Uyomi()

    struct Hello: Decodable { var ready: Bool?, delay: Double?, key: String?, error: String? }
    struct Read: Decodable { var chars: Int?, error: String? }
    struct Hover: Decodable { var here: [CGFloat]?, vertical: Bool?, word: Word?, error: String? }
    struct Anki: Decodable { var status: String?, message: String?, source: String?, forceable: Bool?, notes: [Int]?, error: String? }
    struct Sound: Decodable { var status: String?, path: String?, error: String? }
    struct Count: Decodable { var count: Int?, error: String? }

    struct Word: Decodable {
        struct Example: Decodable { var text: [Piece], translation: String }
        struct Piece: Decodable {
            var text: String, marked: Bool
            init(from decoder: Decoder) throws {
                var list = try decoder.unkeyedContainer()
                text = try list.decode(String.self)
                marked = try list.decode(Bool.self)
            }
        }
        struct Kanji: Decodable { var kanji: String, meaning: String, readings: [Piece] }
        struct Other: Decodable { var index: Int, label: String }
        var card: Int, term: String, reading: String, original: String, inflection: String, note: String
        var common: Int?, commonLabel: String
        /// 10, among the most common words, to 1, very rare; and its place among the words most used.
        var frequency: Int?, rank: Int?
        var senses: [String], more: Int, second: String, example: Example?
        var others: [Other], kanji: [Kanji], audio: Bool
        /// Fractions of the page, one box a character: x, y, width, height.
        var boxes: [[CGFloat]]
    }

    /// Uyomi's source folder, once the reader has connected it in Settings. Nothing about it shows until then.
    @Published private(set) var folder: URL? = UserDefaults.standard.string(forKey: "uyomiFolder")
        .map { URL(fileURLWithPath: $0) }.flatMap { isUyomi($0) ? $0 : nil }

    var available: Bool { folder != nil }

    /// Its code, and the Python environment it runs in.
    static func isUyomi(_ folder: URL) -> Bool {
        let files = FileManager.default
        return files.isExecutableFile(atPath: python(folder).path) && files.fileExists(atPath: folder.appendingPathComponent("uyomi/pipeline.py").path)
    }

    /// Where Uyomi probably is: the folder its Mac app was installed from, else one called Uyomi near Tankō.
    static func suggestion() -> URL? {
        let files = FileManager.default
        var apps = NSWorkspace.shared.urlsForApplications(withBundleIdentifier: "local.uyomi.launcher")
        apps.append(files.homeDirectoryForCurrentUser.appendingPathComponent("Applications/Uyomi.app"))
        var folders = apps.compactMap {
            try? String(contentsOf: $0.appendingPathComponent("Contents/Resources/project_folder.txt"), encoding: .utf8)
        }.map { URL(fileURLWithPath: $0.trimmingCharacters(in: .whitespacesAndNewlines)) }
        let here = Bundle.main.bundleURL.deletingLastPathComponent()
        for near in [here, here.deletingLastPathComponent()] {
            let inside = (try? files.contentsOfDirectory(at: near, includingPropertiesForKeys: nil, options: .skipsHiddenFiles)) ?? []
            folders += ([near] + inside).map { $0.appendingPathComponent("Uyomi") }
        }
        return folders.first(where: isUyomi)
    }

    /// nil disconnects.
    func connect(_ new: URL?) {
        stop()
        failures = 0
        folder = new
        UserDefaults.standard.set(new?.path, forKey: "uyomiFolder")
        if new != nil { UserDefaults.standard.set(true, forKey: "hoverLookup") }
    }

    private(set) var hello = Hello()

    private nonisolated static func python(_ folder: URL) -> URL { folder.appendingPathComponent(".venv/bin/python") }

    private var process: Process?
    private var input: FileHandle?
    private var waiting: [Int: CheckedContinuation<Data?, Never>] = [:]
    private var number = 0
    private var failures = 0
    /// Counts the helpers started: a new one has not read any page yet.
    private(set) var generation = 0
    private let writing = DispatchQueue(label: "uyomi.input", qos: .userInitiated)

    func start() {
        guard process == nil, failures < 3, let folder,
              let helper = Bundle.main.url(forResource: "uyomi_helper", withExtension: "py") else { return }
        signal(SIGPIPE, SIG_IGN)  // a helper that stops must not take the reader with it
        let process = Process(), stdin = Pipe(), stdout = Pipe()
        process.executableURL = Self.python(folder)
        process.arguments = [helper.path, folder.path]
        process.environment = ProcessInfo.processInfo.environment.merging(
            ["PYTHONDONTWRITEBYTECODE": "1", "PYTHONUTF8": "1"]) { $1 }
        process.standardInput = stdin
        process.standardOutput = stdout
        process.standardError = FileHandle.nullDevice
        let lines = Lines()
        stdout.fileHandleForReading.readabilityHandler = { [weak self] handle in
            let data = handle.availableData
            if data.isEmpty { handle.readabilityHandler = nil }
            let found = lines.add(data)
            guard !found.isEmpty else { return }
            DispatchQueue.main.async { MainActor.assumeIsolated { found.forEach { self?.received($0) } } }
        }
        process.terminationHandler = { [weak self] ended in
            DispatchQueue.main.async { MainActor.assumeIsolated { self?.ended(ended) } }
        }
        do { try process.run() } catch { failures = 3; return }
        self.process = process
        generation += 1
        input = stdin.fileHandleForWriting
        Task { if let hello = await ask("hello", as: Hello.self) { self.hello = hello } }
    }

    func stop() {
        let old = process
        process = nil
        input = nil  // closing its input ends the helper
        old?.terminate()
        release()
    }

    private func ended(_ old: Process) {
        guard old === process else { return }
        process = nil
        input = nil
        failures += 1
        release()
    }

    private func release() {
        let all = waiting.values
        waiting = [:]
        all.forEach { $0.resume(returning: nil) }
    }

    private func received(_ line: Data) {
        struct Tag: Decodable { var id: Int }
        guard let id = (try? JSONDecoder().decode(Tag.self, from: line))?.id else { return }
        waiting.removeValue(forKey: id)?.resume(returning: line)
    }

    /// nil when the helper isn't running or stopped before answering.
    func ask<T: Decodable>(_ op: String, _ values: [String: Any] = [:], data: Data? = nil, as type: T.Type) async -> T? {
        start()
        guard let input else { return nil }
        number += 1
        let id = number
        var request = values
        request["op"] = op
        request["id"] = id
        if let data { request["bytes"] = data.count }
        guard var message = try? JSONSerialization.data(withJSONObject: request) else { return nil }
        message.append(10)
        if let data { message.append(data) }
        let answer = await withCheckedContinuation { done in
            waiting[id] = done
            writing.async { try? input.write(contentsOf: message) }
        }
        return answer.flatMap { try? JSONDecoder().decode(T.self, from: $0) }
    }

    /// Cuts the helper's output into lines. Used by one reading thread only.
    private final class Lines: @unchecked Sendable {
        private var rest = Data()
        func add(_ data: Data) -> [Data] {
            rest.append(data)
            var found: [Data] = []
            while let end = rest.firstIndex(of: 10) {
                found.append(Data(rest[rest.startIndex..<end]))
                rest = Data(rest[(end + 1)...])
            }
            return found
        }
    }
}

/// Rest the pointer on a word of the page and its card appears.
@MainActor
final class WordLookup: ObservableObject {
    struct Shown {
        var word: Uyomi.Word
        let page: Int, vertical: Bool
        /// Where the pointer rested, as fractions of the page.
        let here: CGRect
        var anki = Uyomi.Anki()
    }

    @Published private(set) var shown: Shown?
    @Published private(set) var on = UserDefaults.standard.object(forKey: "hoverLookup") as? Bool ?? true
    /// Frame of the card on the canvas, so the pointer can travel onto it.
    var cardFrame = CGRect.zero

    private weak var model: ReaderModel?
    private let book: String
    private let possible: Bool
    private let uyomi = Uyomi.shared
    private var read: [Int] = []
    private var generation = 0
    private var wanted: [Int] = []
    private var reading: Int?
    private var rest: DispatchWorkItem?
    private var leave: DispatchWorkItem?
    private var turn = 0
    private var sound: NSSound?

    init(model: ReaderModel) {
        self.model = model
        book = model.book.id
        possible = Uyomi.shared.available && (model.language ?? "ja") == "ja"
        if active { uyomi.start() }
    }

    /// Uyomi is here and the book may be in Japanese.
    var offered: Bool { possible }
    var active: Bool { possible && on }

    func toggle() {
        on.toggle()
        UserDefaults.standard.set(on, forKey: "hoverLookup")
        if on { model?.canvas?.wantText() } else { close() }
    }

    // MARK: Reading pages ahead

    /// Pages on screen first, then the next ones, so their words are ready before they are turned to.
    func want(_ pages: [Int]) {
        wanted = pages
        readNext()
    }

    private func readNext() {
        if generation != uyomi.generation { (generation, read) = (uyomi.generation, []) }
        guard active, reading == nil, let loader = model?.loader,
              let page = wanted.first(where: { !read.contains($0) && loader[$0] != nil }), let image = loader[page] else { return }
        reading = page
        Task {
            let pixels = await Task.detached(priority: .userInitiated) { Self.pixels(of: image) }.value
            if let pixels {
                _ = await uyomi.ask("page", ["page": key(page), "width": pixels.width, "height": pixels.height],
                                             data: pixels.data, as: Uyomi.Read.self)
            }
            // An unreadable page is not tried again until it is turned to later.
            read.append(page)
            if read.count > 30 { read.removeFirst() }
            reading = nil
            readNext()
        }
    }

    private func key(_ page: Int) -> String { "\(book)#\(page)" }

    private nonisolated static func pixels(of image: CGImage) -> (data: Data, width: Int, height: Int)? {
        let scale = min(1, (6_000_000 / Double(image.width * image.height)).squareRoot())
        let width = max(Int(Double(image.width) * scale), 1), height = max(Int(Double(image.height) * scale), 1)
        var data = Data(count: width * height * 4)
        let drawn = data.withUnsafeMutableBytes { bytes -> Bool in
            guard let ctx = CGContext(data: bytes.baseAddress, width: width, height: height, bitsPerComponent: 8, bytesPerRow: width * 4,
                                      space: CGColorSpace(name: CGColorSpace.sRGB)!, bitmapInfo: CGImageAlphaInfo.noneSkipLast.rawValue) else { return false }
            ctx.interpolationQuality = .high
            ctx.setFillColor(CGColor(gray: 1, alpha: 1))
            ctx.fill(CGRect(x: 0, y: 0, width: width, height: height))
            ctx.draw(image, in: CGRect(x: 0, y: 0, width: width, height: height))
            return true
        }
        return drawn ? (data, width, height) : nil
    }

    // MARK: The pointer

    /// `point` is on the canvas; `place` is the same point as fractions of a page, if it is over one.
    func moved(to point: CGPoint, place: (page: Int, at: CGPoint)?) {
        guard active, model?.covered == false else { return }
        rest?.cancel()
        rest = nil
        if let shown {
            if cardFrame.insetBy(dx: -8, dy: -8).contains(point) || (place?.page == shown.page && shown.here.contains(place!.at)) {
                leave?.cancel()
                leave = nil
                return
            }
            // Time enough to cross to the card, or to rest on another word.
            if leave == nil { leave = after(0.45) { $0.close() } }
        }
        guard let place, keyHeld else { return }
        rest = after((uyomi.hello.delay ?? 200) / 1000) { $0.look(at: place.at, on: place.page) }
    }

    func left() {
        rest?.cancel()
        rest = nil
        if shown != nil, leave == nil { leave = after(0.45) { $0.close() } }
    }

    /// Uyomi can be set to look words up only while a key is held.
    private var keyHeld: Bool {
        switch uyomi.hello.key {
        case "shift": return NSEvent.modifierFlags.contains(.shift)
        case "ctrl": return NSEvent.modifierFlags.contains(.command)
        case "alt": return NSEvent.modifierFlags.contains(.option)
        default: return true
        }
    }

    private func after(_ seconds: Double, _ act: @escaping @MainActor (WordLookup) -> Void) -> DispatchWorkItem {
        let work = DispatchWorkItem { [weak self] in MainActor.assumeIsolated { if let self { act(self) } } }
        DispatchQueue.main.asyncAfter(deadline: .now() + seconds, execute: work)
        return work
    }

    private func look(at point: CGPoint, on page: Int) {
        if generation != uyomi.generation { readNext() }
        guard read.contains(page) else {
            // Still being read: look again shortly, as long as the pointer stays.
            if active, wanted.contains(page) { rest = after(0.15) { $0.look(at: point, on: page) } }
            return
        }
        turn += 1
        let turn = turn
        Task {
            let answer = await uyomi.ask("hover", ["page": key(page), "x": point.x, "y": point.y], as: Uyomi.Hover.self)
            guard turn == self.turn, active else { return }
            if let error = answer?.error { model?.say(error) }
            guard let word = answer?.word, let here = answer?.here.flatMap(CGRect.init(box:)) else { return }
            leave?.cancel()
            leave = nil
            show(Shown(word: word, page: page, vertical: answer?.vertical ?? true, here: here))
        }
    }

    private func show(_ new: Shown) {
        cardFrame = .zero
        shown = new
        Task {
            guard let state = await uyomi.ask("anki", ["card": new.word.card], as: Uyomi.Anki.self),
                  shown?.word.card == new.word.card, shown?.anki.status == nil else { return }
            shown?.anki = state.status == "error" || state.error != nil ? Uyomi.Anki(status: "closed") : state
        }
    }

    func close() {
        rest?.cancel()
        leave?.cancel()
        (rest, leave) = (nil, nil)
        turn += 1
        if shown != nil { shown = nil }
    }

    // MARK: The card's buttons

    func choose(_ other: Uyomi.Word.Other) {
        guard let shown else { return }
        Task {
            guard let word = await uyomi.ask("other", ["card": shown.word.card, "index": other.index], as: Uyomi.Hover.self)?.word,
                  self.shown?.word.card == shown.word.card else { return }
            show(Shown(word: word, page: shown.page, vertical: shown.vertical, here: shown.here))
        }
    }

    /// Adds the word to Anki, with its sentence. A word already there is added again only when asked twice.
    func addToAnki() {
        guard let shown, !["adding", "added"].contains(shown.anki.status) else { return }
        if shown.anki.status == "present" {
            self.shown?.anki.status = "duplicate"
            self.shown?.anki.forceable = true
            return
        }
        let card = shown.word.card, force = shown.anki.status == "duplicate" && shown.anki.forceable == true
        self.shown?.anki = Uyomi.Anki(status: "adding")
        Task {
            let answer = await uyomi.ask("add", ["card": card, "force": force], as: Uyomi.Anki.self)
            let result = answer?.error.map { Uyomi.Anki(status: "error", message: $0) } ?? answer ?? Uyomi.Anki(status: "error", message: "Uyomi didn’t answer.")
            if self.shown?.word.card == card { self.shown?.anki = result }
            else if result.status == "error" { model?.say("\(shown.word.term) wasn’t added to Anki") }
        }
    }

    func showInAnki() {
        guard let notes = shown?.anki.notes, !notes.isEmpty else { return }
        Task { _ = await uyomi.ask("show", ["notes": notes], as: Uyomi.Count.self) }
    }

    func play() {
        guard let card = shown?.word.card else { return }
        Task {
            let answer = await uyomi.ask("audio", ["card": card], as: Uyomi.Sound.self)
            guard let path = answer?.path, !path.isEmpty else { model?.say("No recording of this word"); return }
            sound = NSSound(contentsOfFile: path, byReference: true)
            sound?.play()
        }
    }
}

extension CGRect {
    init?(box: [CGFloat]) {
        guard box.count == 4 else { return nil }
        self.init(x: box[0], y: box[1], width: box[2], height: box[3])
    }
}
