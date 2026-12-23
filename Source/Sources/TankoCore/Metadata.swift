import Foundation

public struct ParsedName: Equatable, Sendable {
    public var name = ""
    public var volume: Double?
    public var chapter: Double?
    public var subtitle = ""
    public var artists: [String] = []
    public var year: Int?
    public var language: String?
    public var label = ""        // "Perfect Edition" and the like
    /// The number was written as a volume or chapter, not guessed from a bare digit.
    public var explicitNumber = false
}

/// Reads what people put in file and folder names.
public enum NameParser {
    /// `loose` also accepts bare numbers ("Akira 03"); too risky for folder names ("Area 51").
    public static func parse(_ raw: String, loose: Bool = true) -> ParsedName {
        var out = ParsedName()
        let text = raw.precomposedStringWithCompatibilityMapping.replacingOccurrences(of: "_", with: " ")
        var (plain, tags) = splitTags(text)

        if let m = plain.firstMatch(of: /^\s*((?:19|20)\d\d)(?:\s*-\s*(?:19|20)\d\d\s+|\s+-\s*)(?=\S)/) {
            out.year = Int(m.1)
            plain = String(plain[m.range.upperBound...])
        }
        readTags(tags, into: &out)
        for (pattern, label) in editions {
            for source in [plain] + tags.map(\.text) where source.range(of: pattern, options: [.regularExpression, .caseInsensitive]) != nil {
                out.label = label
            }
            plain = plain.replacingOccurrences(of: pattern, with: " ", options: [.regularExpression, .caseInsensitive])
        }

        let whole = tidy(plain)
        var spans: [Range<String.Index>] = []
        // A famous title may end in a number: "Eyeshield 21", "Mob Psycho 100".
        if Known.index(ofKey: Names.key(whole)) == nil {
            if let (n, r) = number(plain, volumePatterns) { out.volume = n; spans.append(r) }
            if let (n, r) = number(plain, chapterPatterns), !spans.contains(where: { $0.overlaps(r) }) {
                out.chapter = n
                spans.append(r)
            }
            out.explicitNumber = !spans.isEmpty
            if spans.isEmpty, loose, let (n, r) = number(plain, [#"(?:^|(?<=[\s\-]))(\d{1,4}(?:\.\d+)?)(?=\s*$|\s+-|\s*-\s|\.\s)"#], last: true) {
                out.volume = n
                spans.append(r)
            }
        }
        if let first = spans.map(\.lowerBound).min(), let last = spans.map(\.upperBound).max() {
            out.name = tidy(String(plain[..<first]))
            out.subtitle = tidy(String(plain[last...]))
        } else {
            out.name = whole
        }
        if out.artists.isEmpty {   // "Title - Known Artist"
            for piece in [out.subtitle] + out.name.components(separatedBy: " - ").dropFirst() {
                if let artist = Known.artist(named: piece), !piece.isEmpty {
                    out.artists = [artist]
                    if piece == out.subtitle { out.subtitle = "" } else { out.name = tidy(out.name.replacingOccurrences(of: " - " + piece, with: "")) }
                    break
                }
            }
        }
        if out.language == nil { out.language = language(ofScript: plain) }
        return out
    }

    // MARK: Numbers

    private static let volumePatterns = [
        #"第\s*(\d+(?:\.\d+)?)\s*[巻集]"#, #"(\d+(?:\.\d+)?)\s*巻"#,
        #"(?<![\p{L}\d])(?:volumes?|vol|tome|tomo|band|t|v)\s*[.\-]?\s*(\d+(?:\.\d+)?)(?![\d\p{L}])(?:\s*-\s*[tv]?\d+(?=\s*$))?"#,
    ]
    private static let chapterPatterns = [
        #"第\s*(\d+(?:\.\d+)?)\s*[話章回]"#, #"(\d+(?:\.\d+)?)\s*話"#,
        #"(?<![\p{L}\d])(?:chapters?|chapitre|chap|ch|c|episode|épisode|ep)\s*[.\-]?\s*(\d+(?:\.\d+)?)(?![\d\p{L}])"#,
        #"#\s*(\d+(?:\.\d+)?)"#,
    ]

    private static func number(_ s: String, _ patterns: [String], last: Bool = false) -> (Double, Range<String.Index>)? {
        for pattern in patterns {
            let regex = try! NSRegularExpression(pattern: pattern, options: .caseInsensitive)
            let all = regex.matches(in: s, range: NSRange(s.startIndex..., in: s))
            guard let m = last ? all.last : all.first,
                  let range = Range(m.range, in: s), let digits = Range(m.range(at: 1), in: s),
                  let value = Double(s[digits]) else { continue }
            return (value, range)
        }
        return nil
    }

    private static let editions: [(String, String)] = [
        (#"perfect[\s-]*edition|kanzenban|完全版"#, "Perfect Edition"), (#"(edition|édition)\s+(de\s*)?luxe|deluxe(\s+(edition|édition))?|愛蔵版|豪華版"#, "Deluxe"),
        (#"(full|digital)[\s-]*colou?r(ed)?(\s*(edition|comics))?|フルカラー版?|カラー版"#, "Colour"), (#"新装版"#, "New Edition"), (#"文庫版"#, "Bunko"),
        (#"\bomnibus\b"#, "Omnibus"), (#"(édition|edition)\s+originale|original\s+edition"#, "Original Edition"), (#"ultimate\s+(edition|édition)"#, "Ultimate"),
    ]

    // MARK: Tags

    private struct Tag { let text: String; let square: Bool; let leading: Bool }

    private static func splitTags(_ s: String) -> (String, [Tag]) {
        let regex = try! NSRegularExpression(pattern: #"\[([^\]]*)\]|\(([^)]*)\)|【([^】]*)】"#)
        var plain = "", tags: [Tag] = [], at = s.startIndex
        for m in regex.matches(in: s, range: NSRange(s.startIndex..., in: s)) {
            guard let range = Range(m.range, in: s) else { continue }
            plain += s[at..<range.lowerBound]
            for group in 1...3 {
                guard let r = Range(m.range(at: group), in: s) else { continue }
                tags.append(Tag(text: String(s[r]).trimmingCharacters(in: .whitespaces), square: group != 2,
                                leading: plain.allSatisfy(\.isWhitespace)))
            }
            plain += " "
            at = range.upperBound
        }
        plain += s[at...]
        return (plain, tags)
    }

    private static func readTags(_ tags: [Tag], into out: inout ParsedName) {
        for (i, tag) in tags.enumerated() {
            if let year = Int(tag.text), (1900...2100).contains(year) {
                if out.year == nil { out.year = year }
                // "(Miura) (2004)"
                if i > 0, out.artists.isEmpty, !tags[i - 1].square, isName(tags[i - 1].text) { out.artists = people(tags[i - 1].text) }
                continue
            }
            let words = Names.words(tag.text)
            if out.language == nil, words.count <= 3, let code = words.compactMap({ languages[$0] }).first { out.language = code; continue }
            guard out.artists.isEmpty, isName(tag.text) else { continue }
            if tag.leading && tag.square && Names.hasJapanese(tag.text) || Known.artist(named: tag.text) != nil || looksLikePerson(tag.text) {
                let inner = tag.text.firstMatch(of: /\(([^)]+)\)?/).map { String($0.1) }   // "Circle (Artist)"
                out.artists = people(inner ?? tag.text)
            }
        }
    }

    private static let technical = try! NSRegularExpression(
        pattern: #"\d|digital|scan|raws?\b|team|group|empire|fansub|\brip\b|web|fixed|complete|integrale|intégrale|repack|manga|comics?|press|couleur|noir|rajout|end\b|fin\b|trad|ebook|kindle|kobo|one.?shot|^完$|全.*巻|漫画|マンガ|コミック|雑誌|カラー|版$"#,
        options: .caseInsensitive)

    private static func isName(_ s: String) -> Bool {
        s.count >= 2 && s.count <= 60 && technical.firstMatch(in: s, range: NSRange(s.startIndex..., in: s)) == nil
            && !Names.words(s).contains { languages[$0] != nil && $0.count > 2 }
    }

    private static func looksLikePerson(_ s: String) -> Bool {
        s.wholeMatch(of: /\p{Lu}[\p{L}'’.\-]+(?:,? \p{Lu}[\p{L}'’.\-]*){1,3}/) != nil
    }

    /// Splits "Obata & Ohba", flips "Miura, Kentaro".
    public static func people(_ s: String) -> [String] {
        let commas = s.components(separatedBy: ",").map { $0.trimmingCharacters(in: .whitespaces) }
        if commas.count == 2, commas.allSatisfy({ !$0.isEmpty && !$0.contains(" ") }), !Names.hasJapanese(s) {
            return [commas[1] + " " + commas[0]]
        }
        return s.replacingOccurrences(of: #"\s+(?:et|and|x)\s+|[&/;,、×+]"#, with: "\u{1}", options: .regularExpression)
            .components(separatedBy: "\u{1}").map { $0.trimmingCharacters(in: .whitespaces) }.filter { !$0.isEmpty }
    }

    // MARK: Languages

    static let languages: [String: String] = [
        "fr": "fr", "french": "fr", "vf": "fr", "francais": "fr", "fre": "fr", "fra": "fr",
        "en": "en", "eng": "en", "english": "en", "anglais": "en", "ja": "ja", "jp": "ja", "jpn": "ja", "japanese": "ja",
        "japonais": "ja", "raw": "ja", "raws": "ja", "nihongo": "ja", "es": "es", "spanish": "es", "espanol": "es", "espagnol": "es",
        "it": "it", "ita": "it", "italian": "it", "italiano": "it", "italien": "it", "de": "de", "german": "de", "deutsch": "de", "allemand": "de",
        "ko": "ko", "kr": "ko", "korean": "ko", "coreen": "ko", "zh": "zh", "cn": "zh", "chinese": "zh", "chinois": "zh",
        "pt": "pt", "portuguese": "pt", "portugues": "pt", "portugais": "pt",
    ]

    /// Folder names must match entirely: "French", not "The French Connection".
    static func language(ofFolder name: String) -> String? {
        if name == "日本語" { return "ja" }
        let words = Names.words(name).filter { !["manga", "mangas", "comics", "scans"].contains($0) }
        return words.count == 1 ? languages[words[0]] : nil
    }

    static func language(ofScript s: String) -> String? {
        Names.hasKana(s) || s.contains(where: { "巻話".contains($0) }) ? "ja" : Names.hasHangul(s) ? "ko" : nil
    }

    static func tidy(_ s: String) -> String {
        s.replacingOccurrences(of: #"\s+"#, with: " ", options: .regularExpression)
            .trimmingCharacters(in: CharacterSet(charactersIn: " -–—_.,:~"))
    }
}

/// What we know about one book after combining file name, folders and embedded metadata.
public struct BookInfo: Equatable, Sendable {
    public var series = ""
    /// Other names the series goes by: file names, embedded metadata.
    public var aliases: [String] = []
    public var artists: [String] = []
    /// Parent folder that is probably the artist, used only when nothing better exists.
    public var folderArtist: String?
    public var volume: Double?
    public var chapter: Double?
    public var subtitle = ""
    public var year: Int?
    public var language: String?
    public var label = ""
    public var leftToRight = false
    public var strip = false
    public var pages: Int?
    /// The series is a guess from the file name, not a folder someone named.
    var guessed = false
    public var number: Double? { volume ?? chapter }
}

public enum Metadata {
    private static let western: Set<String> = ["bd", "bds", "bandedessinee", "bandesdessinees", "comic", "comics"]
    private static let strips: Set<String> = ["webtoon", "webtoons", "manhwa", "manhwas", "manhua"]
    private static let generic: Set<String> = western.union(strips).union([
        "manga", "mangas", "books", "library", "bibliotheque", "livres", "shonen", "shojo", "seinen", "josei", "kodomo", "toread",
        "alire", "read", "lu", "lus", "reading", "finished", "termines", "termine", "ongoing", "encours", "completed", "complete", "downloads",
        "telechargements", "new", "nouveau", "nouveautes", "misc", "divers", "autres", "other", "others", "oneshot", "oneshots", "artbooks",
        "series", "collection", "漫画", "コミック", "samples", "archives", "volumes", "chapters", "chapitres", "tomes",
    ])

    static func isGeneric(_ folder: String) -> Bool {
        folder.hasPrefix("_") || NameParser.language(ofFolder: folder) != nil
            || generic.contains(Names.words(folder).joined()) || generic.contains(folder)
    }

    /// Reads all books together, because a folder's other files tell whether it holds one series or many.
    public static func read(_ books: [Book], probes: [String: Probe] = [:]) -> [String: BookInfo] {
        struct Draft { let book: Book; let own: ParsedName; let folder: String?; let artistFolder: String?; let inner: [String] }
        let drafts = books.map { book -> Draft in
            var chain = book.folders, inner: [String] = []
            while chain.count >= 2, !isGeneric(chain[chain.count - 2]), isPart(chain[chain.count - 1], of: chain[chain.count - 2]) {
                inner.insert(chain.removeLast(), at: 0)
            }
            let folder = chain.last.flatMap { isGeneric($0) ? nil : $0 }
            let above = folder == nil ? nil : chain.dropLast().last.flatMap { isGeneric($0) ? nil : $0 }
            return Draft(book: book, own: NameParser.parse(book.title), folder: folder, artistFolder: above, inner: inner)
        }
        var result: [String: BookInfo] = [:]
        for (_, group) in Dictionary(grouping: drafts, by: { "\($0.book.root)/\($0.book.folders.dropLast($0.inner.count).joined(separator: "/"))" }) {
            let names = Set(group.filter { $0.own.number != nil && !$0.own.name.isEmpty }.map { Names.key($0.own.name) })
            let folderKey = group[0].folder.map(Names.key) ?? ""
            let foreign = names.filter { !$0.contains(folderKey) && !folderKey.contains($0) }
            // A folder named after the artist written in the files holds that artist's works.
            let artists = group.contains { d in
                guard let folder = d.folder, !d.own.name.isEmpty, Names.key(d.own.name) != folderKey else { return false }
                return d.own.artists.contains { Names.samePerson(folder, $0) }
            }
            let mixed = group[0].folder == nil || foreign.count >= 2 || artists
            let sharedName = names.count == 1 && group.count > 1
            for d in group {
                var info = BookInfo()
                let own = d.own
                (info.volume, info.chapter, info.subtitle) = (own.volume, own.chapter, own.subtitle)
                (info.artists, info.year, info.language, info.label) = (own.artists, own.year, own.language, own.label)
                if let folder = d.folder, !mixed {
                    let parsed = NameParser.parse(folder, loose: false)
                    info.series = parsed.name.isEmpty ? folder : parsed.name
                    if sharedName && own.explicitNumber && !own.name.isEmpty { info.aliases.append(own.name) }
                    if info.artists.isEmpty { info.artists = parsed.artists }
                    if info.language == nil { info.language = parsed.language }
                    if info.label.isEmpty { info.label = parsed.label }
                    if let above = d.artistFolder, above.rangeOfCharacter(from: .decimalDigits) == nil,
                       Set(Names.words(above)).isDisjoint(with: Names.words(info.series)) { info.folderArtist = above }
                    // "T01 - L'incal noir" reads better with its own title; "HS - …" has no number at all.
                    if own.number == nil { info.subtitle = own.name }
                } else {
                    info.guessed = true
                    info.series = own.name.isEmpty ? (d.book.folders.last ?? own.subtitle) : own.name
                    if own.name.isEmpty, info.series.isEmpty { info.series = d.book.title }
                }
                if !d.inner.isEmpty {
                    let outer = d.inner.map { NameParser.parse($0) }
                    if info.volume == nil, own.chapter != nil { info.volume = outer.compactMap(\.volume).first }
                    let place = outer.map { p in [p.year.map(String.init), p.volume.map { "Volume \(Numbers.text($0))" }]
                        .compactMap { $0 }.joined(separator: " ") }.first { !$0.isEmpty }
                    info.subtitle = ([place, own.name].compactMap { $0 }.filter { !$0.isEmpty }).joined(separator: " · ")
                }
                let folderNames = d.book.folders + [(d.book.root as NSString).lastPathComponent]
                let words = Set(folderNames.map { Names.words($0).joined() })
                info.strip = !words.isDisjoint(with: strips)
                info.leftToRight = info.strip || !words.isDisjoint(with: western)
                if info.language == nil { info.language = folderNames.reversed().compactMap(NameParser.language(ofFolder:)).first }
                if info.language == nil, !words.isDisjoint(with: western.subtracting(["comic", "comics"])) { info.language = "fr" }
                if let probe = probes[d.book.id] { apply(probe, to: &info) }
                result[d.book.id] = info
            }
        }
        return result
    }

    /// Is `folder` one volume (or dated issue) of the series named by its parent, rather than a series itself?
    private static func isPart(_ folder: String, of parent: String) -> Bool {
        let p = NameParser.parse(folder, loose: false)
        guard p.volume != nil || p.chapter != nil || p.year != nil else { return false }
        return p.name.isEmpty || Names.key(p.name) == Names.key(parent) || folder.firstMatch(of: /^\s*(?:19|20)\d\d\s*-/) != nil
    }

    private static func apply(_ probe: Probe, to info: inout BookInfo) {
        info.pages = probe.pages
        if let series = probe.series, !series.isEmpty, series != info.series {
            info.aliases.append(info.guessed ? info.series : series)
            if info.guessed { info.series = series }
        }
        if !probe.artists.isEmpty { info.artists = probe.artists }
        if info.volume == nil && info.chapter == nil { info.volume = probe.number }
        if info.subtitle.isEmpty, let title = probe.title { info.subtitle = title }
        if let code = probe.language { info.language = code }
        if info.year == nil { info.year = probe.year }
        if let rtl = probe.rightToLeft { info.leftToRight = !rtl }
    }
}

extension ParsedName { var number: Double? { volume ?? chapter } }

public enum Numbers {
    public static func text(_ n: Double) -> String { n == n.rounded() ? String(Int(n)) : String(n) }

    /// "3, 7–9" for whole volumes absent between the first and last owned.
    public static func missing(_ owned: [Double]) -> [Int] {
        let whole = Set(owned.filter { $0 == $0.rounded() && $0 >= 0 && $0 < 2000 }.map { Int($0) })
        guard whole.count >= 2, let last = whole.max() else { return [] }
        return (min(1, whole.min()!)...last).filter { !whole.contains($0) && $0 > 0 }
    }

    public static func ranges(_ n: [Int]) -> String {
        var parts: [ClosedRange<Int>] = []
        for i in n { if let l = parts.last, l.upperBound == i - 1 { parts[parts.count - 1] = l.lowerBound...i } else { parts.append(i...i) } }
        return parts.map { $0.count == 1 ? "\($0.lowerBound)" : "\($0.lowerBound)–\($0.upperBound)" }.joined(separator: ", ")
    }
}
