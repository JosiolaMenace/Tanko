import Foundation

/// Changes the reader made by hand. They always win over detection.
public struct Corrections: Codable, Equatable, Sendable {
    public struct Edit: Codable, Equatable, Sendable {
        public var title: String?
        public var artists: [String]?
        public var language: String?
        public init(title: String? = nil, artists: [String]? = nil, language: String? = nil) {
            (self.title, self.artists, self.language) = (title, artists, language)
        }
    }
    /// Keyed by group id.
    public var edits: [String: Edit] = [:]
    /// Pairs of group ids that must be, or must not be, one work.
    public var together: [[String]] = []
    public var apart: [[String]] = []
    public init() {}
}

/// Books of one work in one language (and one kind of edition).
public struct Edition: Identifiable, Sendable {
    public let id: String
    public let language: String?
    public let label: String
    public var books: [Book]
    public let missing: [Int]
    /// Most books have a volume or chapter number, so numbers make good labels.
    public let numbered: Bool

    public var name: String {
        let language = language.map { Locale(identifier: "en").localizedString(forLanguageCode: $0) ?? $0 }
        return [language, label.isEmpty ? nil : label].compactMap { $0 }.joined(separator: " · ")
    }
}

public struct Work: Identifiable, Sendable {
    /// Stable while files keep their names: the smallest group id.
    public let id: String
    public let groups: [String]
    public let title: String
    /// Every other name found, for display and search.
    public let otherTitles: [String]
    public let artists: [String]
    public var editions: [Edition]
    public var books: [Book] { editions.flatMap(\.books) }
    public let searchText: [String]
}

public struct Suggestion: Identifiable, Sendable {
    public let a: String, b: String      // work ids
    public let reason: String
    public var id: String { a + "\u{1}" + b }
}

public struct Catalog: Sendable {
    public var works: [Work] = []
    public var infos: [String: BookInfo] = [:]
    public var suggestions: [Suggestion] = []
    /// Artist names as shown, with the Japanese spelling when known.
    public var artists: [String: String] = [:]
    public private(set) var workOfBook: [String: Int] = [:]

    public init() {}

    public init(books: [Book], probes: [String: Probe] = [:], corrections: Corrections = .init(),
                combine: Bool = true, preferred: [String] = ["en"]) {
        infos = Metadata.read(books, probes: probes)
        var groups = Self.group(books, infos)
        for i in groups.indices {
            if let edit = corrections.edits[groups[i].id] {
                if let title = edit.title { groups[i].title = title; groups[i].aliases.append(groups[i].name) }
                if let artists = edit.artists { groups[i].artists = artists; groups[i].artistsEdited = true }
                if let language = edit.language { groups[i].language = language.isEmpty ? nil : language }
            }
        }
        Self.unifyArtists(&groups)
        let match = Matcher(groups: groups, corrections: corrections, combine: combine)
        works = match.components.map { Self.work(from: $0.map { groups[$0] }, infos: infos, preferred: preferred) }
            .sorted { Formats.naturalOrder($0.title, $1.title) }
        for (i, work) in works.enumerated() { for book in work.books { workOfBook[book.id] = i } }
        var idOfGroup: [String: String] = [:]
        for work in works { for g in work.groups { idOfGroup[g] = work.id } }
        var seen = Set<String>()
        suggestions = match.suggestions.compactMap { a, b, why in
            guard let x = idOfGroup[groups[a].id], let y = idOfGroup[groups[b].id], x != y else { return nil }
            let s = Suggestion(a: min(x, y), b: max(x, y), reason: why)
            return seen.insert(s.id).inserted ? s : nil
        }
        for name in Set(works.flatMap(\.artists)) { artists[name] = Known.nativeArtists[name] }
    }

    public func work(of book: Book) -> Work? { workOfBook[book.id].map { works[$0] } }

    // MARK: Groups

    struct Group {
        let id: String
        let name: String
        var title: String
        var aliases: [String]
        var artists: [String]
        var artistsEdited = false
        var language: String?
        let label: String
        var books: [Book]
        var keys: Set<String> { Set(([title] + aliases).map(Names.key)) }
    }

    /// One group per series name, language and kind of edition.
    private static func group(_ books: [Book], _ infos: [String: BookInfo]) -> [Group] {
        // A volume of unknown language takes that of its neighbours.
        func place(_ b: Book) -> String { b.url.deletingLastPathComponent().path + "|" + Names.key(infos[b.id]!.series) }
        var nearby: [String: [String: Int]] = [:]
        for b in books { if let l = infos[b.id]?.language { nearby[place(b), default: [:]][l, default: 0] += 1 } }
        func language(_ b: Book) -> String? {
            infos[b.id]?.language ?? nearby[place(b)]?.max { ($0.value, $1.key) < ($1.value, $0.key) }?.key
        }
        let grouped = Dictionary(grouping: books) { b -> String in
            let info = infos[b.id]!
            return "\(Names.key(info.series))|\(language(b) ?? "")|\(info.label)"
        }
        return grouped.sorted { $0.key < $1.key }.map { id, books in
            let all = books.map { infos[$0.id]! }
            let name = common(all.map(\.series)) ?? ""
            // An artist printed on a couple of files speaks for the series; the folder is a last resort.
            var artists = common(all.map(\.artists).filter { !$0.isEmpty }) ?? []
            if artists.isEmpty, let folder = common(all.compactMap(\.folderArtist)) { artists = NameParser.people(folder) }
            return Group(id: id, name: name, title: name, aliases: Array(Set(all.flatMap(\.aliases))).sorted(),
                         artists: artists, language: language(books[0]), label: all[0].label, books: books)
        }
    }

    private static func common<T: Hashable>(_ values: [T]) -> T? {
        var count: [T: Int] = [:], first: [T: Int] = [:]
        for (i, v) in values.enumerated() { count[v, default: 0] += 1; if first[v] == nil { first[v] = i } }
        return count.max { ($0.value, -first[$0.key]!) < ($1.value, -first[$1.key]!) }?.key
    }

    /// Gives every artist one spelling, and fills in artists of well-known works.
    private static func unifyArtists(_ groups: inout [Group]) {
        for i in groups.indices where !groups[i].artistsEdited {
            guard let known = groups[i].keys.sorted().lazy.compactMap({ Known.index(ofKey: $0) }).first.map({ Known.works[$0] }) else { continue }
            let mine = groups[i].artists
            if mine.isEmpty {
                groups[i].artists = known.artists
            } else if mine.contains(where: { m in known.artists.contains { Names.samePerson($0, m) } }) {
                groups[i].artists = mine.map { m in known.artists.first { Names.samePerson($0, m) } ?? m }
                for extra in known.artists where !groups[i].artists.contains(extra) { groups[i].artists.append(extra) }
            }
        }
        // Full names first, so bare surnames can attach to them if that is unambiguous.
        var spelling: [String: String] = [:]
        let names = Set(groups.filter { !$0.artistsEdited }.flatMap(\.artists))
        var full = Set(groups.filter(\.artistsEdited).flatMap(\.artists)).sorted()
        for name in names.filter({ Names.words($0).count > 1 }).sorted(by: { ($0.count, $0) > ($1.count, $1) }) {
            let shown = Known.artist(named: name) ?? full.first { Names.samePerson($0, name) } ?? name
            spelling[name] = shown
            if !full.contains(shown) { full.append(shown) }
        }
        for name in names where spelling[name] == nil {
            let candidates = Set(full.filter { Names.samePerson($0, name) })
            spelling[name] = candidates.count == 1 ? candidates.first! : Known.artist(named: name) ?? name
        }
        for i in groups.indices where !groups[i].artistsEdited {
            var seen = Set<String>()
            groups[i].artists = groups[i].artists.map { spelling[$0] ?? $0 }.filter { seen.insert($0).inserted }
        }
    }

    // MARK: Works

    private static func work(from groups: [Group], infos: [String: BookInfo], preferred: [String]) -> Work {
        func rank(_ g: Group) -> [Int] {
            [g.language.flatMap { preferred.firstIndex(of: $0) } ?? preferred.count,
             Known.index(ofKey: Names.key(g.title)) == nil ? 1 : 0, -g.books.count]
        }
        let ordered = groups.sorted { rank($0) == rank($1) ? $0.id < $1.id : rank($0).lexicographicallyPrecedes(rank($1)) }
        // Books that don't say their language belong with the only language there is.
        let languages = Set(ordered.compactMap(\.language)), only = languages.count == 1 ? languages.first : nil
        // An edited title applies to the whole work.
        let title = (ordered.first { $0.title != $0.name } ?? ordered[0]).title
        var seen: Set = [title.lowercased()], artistsSeen = Set<String>()
        let others = ordered.flatMap { [$0.title, $0.name] + $0.aliases }.filter { !$0.isEmpty && seen.insert($0.lowercased()).inserted }
        let artists = (ordered.first(where: \.artistsEdited).map(\.artists) ?? ordered.flatMap(\.artists)).filter { artistsSeen.insert($0).inserted }

        var byEdition: [(key: String, group: Group, books: [Book])] = []
        for g in ordered {
            let key = "\(g.language ?? only ?? "")|\(g.label)"
            if let i = byEdition.firstIndex(where: { $0.key == key }) { byEdition[i].books += g.books } else { byEdition.append((key, g, g.books)) }
        }
        let editions = byEdition.map { key, g, books in
            Edition(id: key, language: g.language ?? only, label: g.label, books: sorted(books, infos),
                    missing: Numbers.missing(books.compactMap { infos[$0.id]?.volume }), numbered: mostlyNumbered(books, infos))
        }
        let known = Set(ordered.flatMap(\.keys)).compactMap { Known.index(ofKey: $0) }.first.map { Known.works[$0].titles } ?? []
        return Work(id: groups.map(\.id).min()!, groups: groups.map(\.id).sorted(), title: title, otherTitles: others, artists: artists,
                    editions: editions,
                    searchText: [title] + others + known + artists + artists.compactMap { Known.nativeArtists[$0] })
    }

    private static func mostlyNumbered(_ books: [Book], _ infos: [String: BookInfo]) -> Bool {
        books.filter { infos[$0.id]?.number != nil }.count * 5 >= books.count * 4
    }

    /// By number when most books have one (specials go last), otherwise in file order.
    private static func sorted(_ books: [Book], _ infos: [String: BookInfo]) -> [Book] {
        guard mostlyNumbered(books, infos) else { return books.sorted { Formats.naturalOrder($0.id, $1.id) } }
        func order(_ b: Book) -> (Double, Double) {
            let i = infos[b.id]
            // Loose chapters come after the volumes that usually contain earlier ones.
            return i?.volume.map { ($0, i?.chapter ?? 0) } ?? i?.chapter.map { (1e6, $0) } ?? (1e9, 0)
        }
        return books.sorted { a, b in
            let x = order(a), y = order(b)
            return x == y ? Formats.naturalOrder(a.id, b.id) : x < y
        }
    }
}

/// Decides which differently named groups are the same work.
private struct Matcher {
    var components: [[Int]] = []
    var suggestions: [(Int, Int, String)] = []

    init(groups: [Catalog.Group], corrections: Corrections, combine: Bool) {
        var parent = Array(groups.indices)
        func root(_ i: Int) -> Int { var i = i; while parent[i] != i { i = parent[i] }; return i }
        let index = Dictionary(uniqueKeysWithValues: groups.enumerated().map { ($1.id, $0) })
        let apart = corrections.apart.compactMap { p -> (Int, Int)? in
            guard p.count == 2, let a = index[p[0]], let b = index[p[1]] else { return nil }
            return (a, b)
        }
        func forbidden(_ a: Int, _ b: Int) -> Bool {
            let x = root(a), y = root(b)
            return apart.contains { let p = root($0.0), q = root($0.1); return (p == x && q == y) || (p == y && q == x) }
        }
        func join(_ a: Int, _ b: Int) { if root(a) != root(b), !forbidden(a, b) { parent[max(root(a), root(b))] = min(root(a), root(b)) } }

        for pair in corrections.together where pair.count == 2 {
            if let a = index[pair[0]], let b = index[pair[1]] { join(a, b) }
        }
        let evidence = Evidence(groups)
        var maybe: [(Int, Int, String)] = []
        for a in groups.indices {
            for b in groups.indices where b > a {
                switch evidence.compare(a, b) {
                case .same where combine: join(a, b)
                case .same: maybe.append((a, b, "Matching titles"))
                case .maybe(let why): maybe.append((a, b, why))
                case .different: break
                }
            }
        }
        suggestions = maybe.filter { root($0.0) != root($0.1) && !forbidden($0.0, $0.1) }
        var found: [Int: [Int]] = [:]
        for i in groups.indices { found[root(i), default: []].append(i) }
        components = found.keys.sorted().map { found[$0]! }
    }
}

private struct Evidence {
    enum Verdict { case same, maybe(String), different }
    private struct Facts { let keys: Set<String>; let known: Set<Int>; let words: Set<String>; let title: String; let parts: [String] }
    private let groups: [Catalog.Group]
    private let facts: [Facts]
    private var commonness: [String: Int] = [:]

    init(_ groups: [Catalog.Group]) {
        self.groups = groups
        facts = groups.map { g in
            let keys = g.keys
            // "GTO - Great Teacher Onizuka", "Title: Subtitle"
            let parts = g.title.components(separatedBy: " - ") + [g.title]
            return Facts(keys: keys, known: Set(keys.union(parts.map(Names.key)).compactMap { Known.index(ofKey: $0) }),
                         words: Set(([g.title] + g.aliases).flatMap(Names.words).filter { $0.count >= 5 }),
                         title: Names.key(g.title), parts: parts)
        }
        for f in facts { for w in f.words { commonness[w, default: 0] += 1 } }
    }

    func compare(_ a: Int, _ b: Int) -> Verdict {
        let x = facts[a], y = facts[b], artists = sameArtists(groups[a].artists, groups[b].artists)
        if artists != false {
            if !x.keys.isDisjoint(with: y.keys) || !x.known.isDisjoint(with: y.known) { return .same }
            if initials(x, y) || initials(y, x) { return .same }
        } else {
            // Same name, different people: two different works.
            return x.title == y.title ? .maybe("Same title, different artists") : .different
        }
        // Different well-known works never match, however alike they look.
        if !x.known.isEmpty && !y.known.isEmpty { return .different }
        let digitsMatch = x.title.filter(\.isNumber) == y.title.filter(\.isNumber)
        if digitsMatch, min(x.title.count, y.title.count) >= 6 {
            let likeness = Names.similarity(x.title, y.title)
            let extends = x.title.hasPrefix(y.title) || y.title.hasPrefix(x.title)
            // "Dragon Ball Z" extends "Dragon Ball"; a misspelling doesn't extend anything.
            if likeness >= (artists == true ? 0.8 : 0.9), !extends { return .same }
            if likeness >= 0.8 { return .maybe("Very similar titles") }
        }
        let la = groups[a].language, lb = groups[b].language
        // Within one language a different title means a different work ("L'Incal", "Avant l'Incal").
        guard la != lb, la != nil, lb != nil else { return .different }
        // A shared proper name survives translation: "Bonne nuit Punpun", "Oyasumi Punpun".
        let shared = x.words.intersection(y.words).filter { commonness[$0] == 2 }.sorted()
        if let word = shared.first {
            return artists == true ? .same : .maybe("Both mention “\(word.capitalized)”")
        }
        if artists == true { return .maybe("Same artist, different language") }
        return .different
    }

    /// nil when either side is unknown.
    private func sameArtists(_ a: [String], _ b: [String]) -> Bool? {
        guard !a.isEmpty, !b.isEmpty else { return nil }
        return a.contains { x in b.contains { Names.samePerson(x, $0) } }
    }

    private func initials(_ short: Facts, _ long: Facts) -> Bool {
        guard (3...6).contains(short.title.count) else { return false }
        return long.parts.contains { part in
            let words = Names.words(part)
            return words.count >= 3 && String(words.compactMap(\.first)) == short.title
        }
    }
}
