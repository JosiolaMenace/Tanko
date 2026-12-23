import AppKit
import TankoCore

struct ReaderPrefs: Codable, Equatable {
    enum Mode: String, Codable, CaseIterable { case single, double, strip }
    var mode: Mode = .double
    var rightToLeft = true
    var fitWidth = false
    var crop: Bool?
}

struct BookState: Codable, Equatable {
    var page = 0
    var pageCount = 0
    var finished = false
    var lastOpened: Date?
    /// Pages forced to stand alone in two-page view; nil means just the cover.
    var solo: [Int]?
    var bookmarks: [Int]?
    var coverPage: Int?
    /// Left out of Continue Reading until opened again.
    var hidden: Bool?

    var progress: Double {
        finished ? 1 : pageCount > 1 ? Double(page) / Double(pageCount - 1) : 0
    }
    var started: Bool { !finished && lastOpened != nil }
}

struct DayLog: Codable, Equatable {
    var pages = 0
    var seconds = 0.0
}

/// Which books exist, and where the reader is in each. Saved as JSON in Application Support.
@MainActor
final class LibraryStore: ObservableObject {
    private struct Saved: Codable {
        var folders: [String] = []
        var files: [String] = []
        var states: [String: BookState] = [:]
        /// Keyed by group id (see `Work.groups`).
        var prefs: [String: ReaderPrefs] = [:]
        var corrections = Corrections()
        var favourites: Set<String> = []
        var added: [String: Date] = [:]
        var log: [String: DayLog] = [:]

        init() {}
        init(from decoder: Decoder) throws {
            // Libraries saved by older versions lack the newer fields.
            let c = try decoder.container(keyedBy: CodingKeys.self)
            folders = try c.decodeIfPresent([String].self, forKey: .folders) ?? []
            files = try c.decodeIfPresent([String].self, forKey: .files) ?? []
            states = try c.decodeIfPresent([String: BookState].self, forKey: .states) ?? [:]
            prefs = try c.decodeIfPresent([String: ReaderPrefs].self, forKey: .prefs) ?? [:]
            corrections = try c.decodeIfPresent(Corrections.self, forKey: .corrections) ?? Corrections()
            favourites = try c.decodeIfPresent(Set<String>.self, forKey: .favourites) ?? []
            added = try c.decodeIfPresent([String: Date].self, forKey: .added) ?? [:]
            log = try c.decodeIfPresent([String: DayLog].self, forKey: .log) ?? [:]
        }
    }

    enum Problem { case missing, forbidden }

    @Published private(set) var catalog = Catalog()
    @Published private(set) var scanning = false
    @Published private(set) var scannedOnce = false
    @Published private(set) var problems: [String: Problem] = [:]
    /// Not @Published: progress saved on every page turn must not redraw the library hidden behind the reader.
    private var saved = Saved()
    var quiet = false { didSet { if !quiet { objectWillChange.send() } } }

    private(set) var books: [Book] = []
    private var bookIDs: Set<String> = []
    private var pendingSave: DispatchWorkItem?
    private var scanID = 0
    private var watcher: FolderWatcher?

    static let folder: URL = {
        let folder = FileManager.default.urls(for: .applicationSupportDirectory, in: .userDomainMask)[0]
            .appendingPathComponent("Tanko")
        try? FileManager.default.createDirectory(at: folder, withIntermediateDirectories: true)
        return folder
    }()
    private static let file = folder.appendingPathComponent("library.json")

    init() {
        if let data = try? Data(contentsOf: Self.file) {
            if let decoded = try? JSONDecoder().decode(Saved.self, from: data) {
                saved = decoded
                Self.backUp()
            } else {
                // Never overwrite a library we failed to read.
                let backup = Self.file.deletingPathExtension().appendingPathExtension("unreadable.json")
                try? FileManager.default.removeItem(at: backup)
                try? FileManager.default.copyItem(at: Self.file, to: backup)
            }
        }
        rescan()
    }

    /// Keeps one copy per day for a week.
    private static func backUp() {
        let folder = folder.appendingPathComponent("Backups"), files = FileManager.default
        try? files.createDirectory(at: folder, withIntermediateDirectories: true)
        let today = folder.appendingPathComponent("library-\(day()).json")
        if !files.fileExists(atPath: today.path) { try? files.copyItem(at: file, to: today) }
        let old = ((try? files.contentsOfDirectory(atPath: folder.path)) ?? []).filter { $0.hasPrefix("library-") }.sorted().dropLast(7)
        for name in old { try? files.removeItem(at: folder.appendingPathComponent(name)) }
    }

    private static func day(_ date: Date = Date()) -> String {
        date.formatted(.iso8601.year().month().day().timeZone(separator: .omitted).dateSeparator(.dash)).prefix(10).description
    }

    private func change(_ edit: (inout Saved) -> Void) {
        if !quiet { objectWillChange.send() }
        edit(&saved)
        scheduleSave()
    }

    var folders: [String] { saved.folders }

    // MARK: Books

    func state(_ book: Book) -> BookState { saved.states[book.id] ?? BookState() }

    func update(_ book: Book, _ edit: (inout BookState) -> Void) {
        var state = state(book)
        edit(&state)
        guard state != saved.states[book.id] else { return }
        change { $0.states[book.id] = state }
    }

    func info(_ book: Book) -> BookInfo { catalog.infos[book.id] ?? Metadata.read([book])[book.id]! }

    func work(of book: Book) -> Work { catalog.work(of: book) ?? Catalog(books: [book]).works[0] }

    func work(_ id: String) -> Work? { catalog.works.first { $0.groups.contains(id) } }

    /// "Volume 3", "Chapter 12", or the book's own name when numbers don't apply.
    func label(_ book: Book) -> String {
        let info = info(book), edition = work(of: book).editions.first { $0.books.contains(book) }
        if edition?.numbered != false {
            if let v = info.volume { return "Volume \(Numbers.text(v))" + (info.chapter.map { ", chapter \(Numbers.text($0))" } ?? "") }
            if let c = info.chapter { return "Chapter \(Numbers.text(c))" }
        }
        var name = info.subtitle
        if let year = info.year, !name.isEmpty, !name.contains(String(year)) { name += " (\(year))" }
        if let v = info.volume, !name.isEmpty { name += " \(Numbers.text(v))" }
        return name.isEmpty ? book.displayTitle : name
    }

    /// The label, plus the language when the work exists in several.
    func detail(_ book: Book) -> String {
        let work = work(of: book)
        guard work.editions.count > 1, let e = work.editions.first(where: { $0.books.contains(book) }), !e.name.isEmpty else { return label(book) }
        return label(book) + " · " + e.name
    }

    /// Full name for the reader and the Continue panel.
    func title(_ book: Book) -> String {
        let work = work(of: book)
        return work.books.count == 1 && info(book).number == nil ? work.title : work.title + ", " + label(book).prefixLowercased
    }

    func neighbour(of book: Book, _ offset: Int) -> Book? {
        guard let books = work(of: book).editions.first(where: { $0.books.contains(book) })?.books,
              let i = books.firstIndex(of: book) else { return nil }
        let here = info(book).number, step = offset > 0 ? 1 : -1
        // Another copy of the same volume isn't the next one.
        var j = i + step
        while books.indices.contains(j), let here, info(book).chapter == info(books[j]).chapter, info(books[j]).number == here { j += step }
        return books.indices.contains(j) ? books[j] : nil
    }

    /// Books in progress, and the next volume after one just finished; most recent first.
    var continueReading: [Book] {
        var found: [(Book, Date)] = []
        for work in catalog.works {
            for edition in work.editions {
                guard let last = edition.books.filter({ state($0).lastOpened != nil })
                    .max(by: { state($0).lastOpened! < state($1).lastOpened! }) else { continue }
                let date = state(last).lastOpened!
                if state(last).finished {
                    if let next = neighbour(of: last, 1), !state(next).finished, state(next).lastOpened == nil { found.append((next, date)) }
                }
                found += edition.books.filter { state($0).started }.map { ($0, state($0).lastOpened!) }
            }
        }
        return found.filter { state($0.0).hidden != true }.sorted { $0.1 > $1.1 }.map(\.0)
    }

    var recent: [Book] {
        Array(books.filter { state($0).lastOpened != nil }.sorted { state($0).lastOpened! > state($1).lastOpened! }.prefix(12))
    }

    func markRead(_ books: [Book], _ read: Bool) {
        change { saved in
            for book in books {
                var state = saved.states[book.id] ?? BookState()
                state.finished = read
                if !read { (state.page, state.lastOpened) = (0, nil) }
                saved.states[book.id] = state
            }
        }
    }

    // MARK: Works

    enum Status { case unread, reading, finished }

    /// Copies of one volume count once; specials without a number don't count when the rest have one.
    private func volumes(_ edition: Edition) -> [[Book]] {
        guard edition.numbered else { return edition.books.map { [$0] } }
        return Array(Dictionary(grouping: edition.books.filter { info($0).number != nil }) { "\(info($0).volume ?? -1)|\(info($0).chapter ?? -1)" }.values)
    }
    func volumeCount(_ edition: Edition) -> Int { volumes(edition).count }
    func readCount(_ edition: Edition) -> Int { volumes(edition).filter { $0.contains { state($0).finished } }.count }

    /// Finishing any one edition finishes the work.
    func status(_ work: Work) -> Status {
        if work.editions.contains(where: { readCount($0) == volumeCount($0) }) { return .finished }
        return work.books.contains { state($0).finished || state($0).lastOpened != nil } ? .reading : .unread
    }

    func lastRead(_ work: Work) -> Date? { work.books.compactMap { state($0).lastOpened }.max() }
    func added(_ work: Work) -> Date { work.books.compactMap { saved.added[$0.id] }.max() ?? .distantPast }

    /// Edition being read, else the reader's language (editions are already in that order).
    func currentEdition(_ work: Work) -> Edition {
        work.editions.max { a, b in
            (a.books.compactMap { state($0).lastOpened }.max() ?? .distantPast) < (b.books.compactMap { state($0).lastOpened }.max() ?? .distantPast)
        }.flatMap { e in e.books.contains { state($0).lastOpened != nil } ? e : nil } ?? work.editions[0]
    }

    /// Where "Read" should start.
    func nextToRead(_ edition: Edition) -> Book {
        let started = edition.books.filter { state($0).started }.max { state($0).lastOpened! < state($1).lastOpened! }
        if let started { return started }
        let lastRead = edition.books.lastIndex { state($0).finished }
        if let i = lastRead, let next = edition.books[i...].first(where: { !state($0).finished }) { return next }
        return edition.books.first { !state($0).finished } ?? edition.books[0]
    }

    func isFavourite(_ work: Work) -> Bool { !saved.favourites.isDisjoint(with: work.groups) }
    func toggleFavourite(_ work: Work) {
        let on = !isFavourite(work)
        change { $0.favourites.subtract(work.groups); if on { $0.favourites.insert(work.id) } }
    }

    func prefs(_ book: Book) -> ReaderPrefs {
        for group in work(of: book).groups { if let p = saved.prefs[group] { return p } }
        let info = info(book)
        var prefs = ReaderPrefs()
        prefs.mode = info.strip ? .strip : ReaderPrefs.Mode(rawValue: UserDefaults.standard.string(forKey: "defaultMode") ?? "") ?? .double
        prefs.rightToLeft = !info.leftToRight
        return prefs
    }
    func hasPrefs(_ book: Book) -> Bool { work(of: book).groups.contains { saved.prefs[$0] != nil } }

    func setPrefs(_ prefs: ReaderPrefs, for book: Book) {
        let groups = work(of: book).groups
        change { saved in for g in groups { saved.prefs[g] = prefs } }
    }

    // MARK: Corrections

    var corrections: Corrections { saved.corrections }

    private func correct(_ edit: (inout Corrections) -> Void) {
        change { edit(&$0.corrections) }
        reorganise()
    }

    func edit(_ work: Work, title: String, artists: [String], languages: [String: String]) {
        correct { c in
            for group in work.groups {
                var e = c.edits[group] ?? .init()
                if title != work.title { e.title = title }
                if artists != work.artists { e.artists = artists }
                if let language = languages[group] { e.language = language }
                if e != .init() { c.edits[group] = e }
            }
        }
    }
    func isEdited(_ work: Work) -> Bool { work.groups.contains { saved.corrections.edits[$0] != nil } }
    func resetEdits(_ work: Work) { correct { c in work.groups.forEach { c.edits[$0] = nil } } }

    func combine(_ a: Work, _ b: Work) {
        correct { c in
            c.apart.removeAll { p in p.contains { a.groups.contains($0) } && p.contains { b.groups.contains($0) } }
            c.together.append([a.id, b.id])
        }
    }

    func keepApart(_ a: Work, _ b: Work) {
        correct { c in for x in a.groups { for y in b.groups { c.apart.append([x, y]) } } }
    }

    func separate(_ group: String, from work: Work) {
        correct { c in
            c.together.removeAll { $0.contains(group) }
            for other in work.groups where other != group { c.apart.append([group, other]) }
        }
    }

    /// A readable name for one of a work's groups.
    func groupName(_ id: String, in work: Work) -> String {
        let books = work.books.filter { groupID($0) == id }
        let name = books.first.map { info($0).series } ?? id
        let language = id.components(separatedBy: "|").dropFirst().first.flatMap { $0.isEmpty ? nil : Locale(identifier: "en").localizedString(forLanguageCode: $0) }
        return [name, language].compactMap { $0 }.joined(separator: " · ")
    }
    private func groupID(_ book: Book) -> String? {
        let info = info(book), key = Names.key(info.series)
        return work(of: book).groups.first { $0 == "\(key)|\(info.language ?? "")|\(info.label)" }
            ?? work(of: book).groups.first { $0.hasPrefix(key + "|") }
    }

    /// Same volume, same edition, more than one file.
    var duplicates: [(work: Work, label: String, books: [Book])] {
        catalog.works.flatMap { work in
            work.editions.flatMap { edition in
                Dictionary(grouping: edition.books.filter { info($0).number != nil }) { "\(info($0).volume ?? -1)|\(info($0).chapter ?? -1)" }
                    .values.filter { $0.count > 1 }
                    .map { (work, label($0[0]) + (edition.name.isEmpty ? "" : " · " + edition.name), $0) }
            }
        }.sorted { Formats.naturalOrder($0.0.title + $0.1, $1.0.title + $1.1) }
    }

    private struct LastCopy: LocalizedError { var errorDescription: String? { "The other copy is gone, so this is now the only one. It was left in place." } }

    /// Only ever removes a spare: another copy must exist on disk at this very moment.
    func moveToTrash(_ book: Book) throws {
        let others = duplicates.first { $0.books.contains(book) }?.books.filter { $0 != book } ?? []
        guard others.contains(where: { FileManager.default.fileExists(atPath: $0.id) }) else { throw LastCopy() }
        try FileManager.default.trashItem(at: book.url, resultingItemURL: nil)
        change { $0.files.removeAll { $0 == book.id } }
        rescan()
    }

    // MARK: Reading log

    func log(pages: Int, seconds: Double) {
        change { $0.log[Self.day(), default: DayLog()].pages += pages; $0.log[Self.day(), default: DayLog()].seconds += seconds }
    }

    func log(daysAgo: Int) -> (date: Date, log: DayLog) {
        let date = Calendar.current.date(byAdding: .day, value: -daysAgo, to: Date())!
        return (date, saved.log[Self.day(date)] ?? DayLog())
    }
    var totalLog: DayLog { saved.log.values.reduce(into: DayLog()) { $0.pages += $1.pages; $0.seconds += $1.seconds } }
    var finishedCount: Int { books.filter { state($0).finished }.count }

    // MARK: Files

    /// Adds files or folders and returns the book to open if exactly one file was given.
    @discardableResult
    func add(_ urls: [URL]) -> Book? {
        var single: Book?
        change { saved in
            for url in urls.map(\.standardizedFileURL) {
                var isDir: ObjCBool = false
                guard FileManager.default.fileExists(atPath: url.path, isDirectory: &isDir) else { continue }
                if isDir.boolValue {
                    if !saved.folders.contains(where: { url.path == $0 || url.path.hasPrefix($0 + "/") }) {
                        saved.folders.removeAll { $0.hasPrefix(url.path + "/") }   // now covered by the parent
                        saved.folders.append(url.path)
                    }
                } else if Formats.isBookFile(url) {
                    let known = books.first { $0.id == url.path }
                    if known == nil && !saved.files.contains(url.path) { saved.files.append(url.path) }
                    single = known ?? Book(url: url, root: nil)
                }
            }
        }
        rescan()
        return urls.count == 1 ? single : nil
    }

    func removeFolder(_ path: String) {
        change { $0.folders.removeAll { $0 == path } }
        rescan()
    }

    /// The folder was moved: everything known about its books moves along.
    func relocate(_ old: String, to new: String) {
        func moved(_ path: String) -> String { path.hasPrefix(old + "/") ? new + path.dropFirst(old.count) : path }
        change { saved in
            saved.folders = saved.folders.filter { $0 != new }.map { $0 == old ? new : $0 }
            saved.states = Dictionary(saved.states.map { (moved($0.key), $0.value) }, uniquingKeysWith: Self.newer)
            saved.added = Dictionary(saved.added.map { (moved($0.key), $0.value) }, uniquingKeysWith: min)
        }
        rescan()
    }

    private static func newer(_ a: BookState, _ b: BookState) -> BookState {
        (a.lastOpened ?? .distantPast) > (b.lastOpened ?? .distantPast) ? a : b
    }

    func isLooseFile(_ book: Book) -> Bool { saved.files.contains(book.id) }

    func removeFile(_ book: Book) {
        change { $0.files.removeAll { $0 == book.id } }
        rescan()
    }

    // MARK: Scanning

    private struct Options { let corrections: Corrections, combine: Bool, preferred: [String], number: Int }
    /// Raised at each correction, so that an older sort finishing late never undoes it.
    private var sortNumber = 0
    private var options: Options {
        let defaults = UserDefaults.standard
        let mine = Locale.preferredLanguages.compactMap { Locale(identifier: $0).language.languageCode?.identifier }
        let preferred = defaults.string(forKey: "titleLanguage") == "original" ? ["ja", "ko", "zh"] + mine : mine + ["en"]
        return Options(corrections: saved.corrections, combine: defaults.object(forKey: "combineWorks") as? Bool ?? true, preferred: preferred, number: sortNumber)
    }

    func rescan() {
        scanID += 1
        let id = scanID, folders = saved.folders, files = saved.files, options = options
        scanning = true
        if watcher?.paths != folders { watcher = FolderWatcher(folders) { [weak self] in self?.rescan() } }
        Task.detached(priority: .userInitiated) {
            var seen = Set<String>(), all: [Book] = [], problems: [String: Problem] = [:]
            for folder in folders {
                do { _ = try FileManager.default.contentsOfDirectory(atPath: folder) } catch {
                    let code = (error as NSError).code
                    problems[folder] = code == NSFileReadNoPermissionError ? .forbidden : .missing
                    continue
                }
                all += Scanner.books(in: URL(fileURLWithPath: folder)).filter { seen.insert($0.id).inserted }
            }
            for path in files where FileManager.default.fileExists(atPath: path) && seen.insert(path).inserted {
                all.append(Book(url: URL(fileURLWithPath: path), root: nil))
            }
            let found = all, broken = problems
            let known = ProbeStore.shared.known(found)
            await self.organise(found, known.probes, options, id: id, problems: broken)
            guard !known.unread.isEmpty else { return }
            // Look inside new files afterwards, so the library shows up immediately.
            let more = ProbeStore.shared.read(known.unread)
            guard !more.isEmpty else { return }
            await self.organise(found, known.probes.merging(more) { $1 }, options, id: id, problems: broken)
        }
    }

    private func reorganise() {
        sortNumber += 1
        let books = books, options = options, id = scanID
        Task.detached(priority: .userInitiated) {
            await self.organise(books, ProbeStore.shared.known(books).probes, options, id: id, problems: nil)
        }
    }

    func settingsChanged() { reorganise() }

    nonisolated private func organise(_ books: [Book], _ probes: [String: Probe], _ options: Options, id: Int,
                                      problems: [String: Problem]?) async {
        let catalog = Catalog(books: books, probes: probes, corrections: options.corrections,
                              combine: options.combine, preferred: options.preferred)
        await MainActor.run {
            guard id == self.scanID else { return }
            guard options.number == self.sortNumber else {
                if let problems { self.books = books; self.problems = problems; self.reorganise() }
                return
            }
            self.books = books
            self.bookIDs = Set(books.map(\.id))
            self.catalog = catalog
            if let problems { self.problems = problems }
            self.scanning = false
            self.scannedOnce = true
            self.noteNewBooks()
            self.recoverMoved()
        }
    }

    private func noteNewBooks() {
        let new = books.filter { saved.added[$0.id] == nil }
        guard !new.isEmpty else { return }
        change { saved in for b in new { saved.added[b.id] = Date() } }
    }

    /// Files that were moved or renamed keep their progress: matched by name, or by series, volume and length.
    private func recoverMoved() {
        let lost = saved.states.filter { !bookIDs.contains($0.key) && ($0.value.lastOpened != nil || $0.value.finished) }
            .filter { path, _ in !problems.keys.contains { path.hasPrefix($0 + "/") } && !FileManager.default.fileExists(atPath: path) }
        guard !lost.isEmpty else { return }
        let fresh = books.filter { saved.states[$0.id] == nil }
        let byName = Dictionary(grouping: fresh) { $0.url.lastPathComponent }
        var found: [String: BookState] = [:], used: [String] = []
        for (path, state) in lost {
            var target = byName[(path as NSString).lastPathComponent] ?? []
            if target.count != 1 {
                let old = NameParser.parse(((path as NSString).lastPathComponent as NSString).deletingPathExtension)
                guard !old.name.isEmpty, let volume = old.volume else { continue }
                let key = Names.key(old.name)
                target = fresh.filter { b in
                    guard info(b).volume == volume, let pages = info(b).pages, abs(pages - state.pageCount) <= 4 else { return false }
                    return work(of: b).searchText.contains { Names.key($0) == key }
                }
            }
            if target.count == 1 { used.append(path); found[target[0].id] = found[target[0].id].map { Self.newer($0, state) } ?? state }
        }
        // Each lost place is used once, or another edition of the volume could claim it later.
        if !found.isEmpty { change { saved in saved.states.merge(found) { old, _ in old }; used.forEach { saved.states[$0] = nil } } }
    }

    // MARK: Saving

    private func scheduleSave() {
        pendingSave?.cancel()
        let work = DispatchWorkItem { [weak self] in self?.saveNow() }
        pendingSave = work
        DispatchQueue.main.asyncAfter(deadline: .now() + 0.5, execute: work)
    }

    func saveNow() {
        pendingSave?.cancel()
        pendingSave = nil
        do { try JSONEncoder().encode(saved).write(to: Self.file, options: .atomic) }
        catch { NSLog("Tanko: could not save library: \(error)") }
    }
}
