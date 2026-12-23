import CoreFoundation
import Foundation

/// Reduces names to comparable keys: "よつばと!", "Yotsubato" and "YOTSUBA TO" all become "yotsubato".
public enum Names {
    private static let lock = NSLock()
    private static var cache: [String: [String]] = [:]

    public static func hasJapanese(_ s: String) -> Bool { hasKana(s) || s.unicodeScalars.contains { isHan($0) } }
    public static func hasKana(_ s: String) -> Bool { s.unicodeScalars.contains { (0x3041...0x30FF).contains($0.value) && $0.value != 0x30FB } }
    public static func hasHangul(_ s: String) -> Bool { s.unicodeScalars.contains { (0xAC00...0xD7AF).contains($0.value) } }
    private static func isHan(_ u: Unicode.Scalar) -> Bool { (0x3400...0x9FFF).contains(u.value) || u.value == 0x3005 }

    /// Latin reading, one entry per word.
    static func romanized(_ s: String) -> String {
        guard hasJapanese(s) else { return s }
        let text = s as CFString
        let tokens = CFStringTokenizerCreate(nil, text, CFRangeMake(0, CFStringGetLength(text)),
                                             kCFStringTokenizerUnitWord, Locale(identifier: "ja") as CFLocale)
        var words: [String] = []
        while CFStringTokenizerAdvanceToNextToken(tokens) != [] {
            if let latin = CFStringTokenizerCopyCurrentTokenAttribute(
                tokens, kCFStringTokenizerAttributeLatinTranscription) as? String {
                words.append(latin)
            }
        }
        return words.joined(separator: " ")
    }

    /// Lowercase Latin words without accents, punctuation or long-vowel spelling differences.
    public static func words(_ s: String) -> [String] {
        lock.lock()
        if let hit = cache[s] { lock.unlock(); return hit }
        lock.unlock()
        let latin = romanized(s.precomposedStringWithCompatibilityMapping)
            .folding(options: [.caseInsensitive, .diacriticInsensitive, .widthInsensitive], locale: Locale(identifier: "en_US"))
            .lowercased()
        let result = latin.split { !$0.isLetter && !$0.isNumber }.map { word -> String in
            var w = String(word)
            // Kentarou / Kentaroo / Kentarō
            for (long, short) in [("ou", "o"), ("oo", "o"), ("uu", "u")] { w = w.replacingOccurrences(of: long, with: short) }
            return w
        }
        lock.lock()
        if cache.count > 20_000 { cache.removeAll() }
        cache[s] = result
        lock.unlock()
        return result
    }

    private static let articles: Set<String> = ["the", "le", "la", "les", "l", "un", "une", "a", "an"]
    private static let joiners: Set<String> = ["and", "et"]

    /// Key for a title. Falls back to the raw text for names made only of symbols.
    public static func key(_ title: String) -> String {
        var words = words(title)
        while words.count > 1, articles.contains(words[0]) { words.removeFirst() }
        let joined = words.filter { !joiners.contains($0) }.joined()
        return joined.isEmpty ? title.lowercased().trimmingCharacters(in: .whitespaces) : joined
    }

    /// 1 for identical strings, 0 for nothing in common.
    public static func similarity(_ a: String, _ b: String) -> Double {
        let longest = max(a.count, b.count)
        return longest == 0 ? 1 : 1 - Double(distance(Array(a), Array(b))) / Double(longest)
    }

    static func distance(_ a: [Character], _ b: [Character]) -> Int {
        if a.isEmpty || b.isEmpty { return max(a.count, b.count) }
        var row = Array(0...b.count)
        for i in 1...a.count {
            var diagonal = row[0]
            row[0] = i
            for j in 1...b.count {
                let cost = a[i - 1] == b[j - 1] ? diagonal : min(diagonal, row[j], row[j - 1]) + 1
                diagonal = row[j]
                row[j] = cost
            }
        }
        return row[b.count]
    }

    /// Same person? Handles name order, scripts, long vowels and bare surnames ("Miura" / "三浦建太郎").
    public static func samePerson(_ a: String, _ b: String) -> Bool {
        let x = words(a), y = words(b)
        guard !x.isEmpty, !y.isEmpty else { return a == b }
        let jx = x.joined(), jy = y.joined()
        if jx == jy || x.sorted() == y.sorted() { return true }
        // Kana given names split unpredictably ("i ni o"), so compare glued rotations as well.
        func rotations(_ w: [String]) -> [String] { w.indices.map { (w[$0...] + w[..<$0]).joined() } }
        if x.count > 1, y.count > 1 {
            return !Set(rotations(x)).isDisjoint(with: rotations(y))
                || (x.count == y.count && similarity(x.sorted().joined(), y.sorted().joined()) >= 0.9)
        }
        let (single, full, fullName) = x.count == 1 ? (jx, y, b) : (jy, x, a)
        guard single.count >= 3, full.count > 1 else { return false }
        // Surname first in Japanese, last elsewhere.
        return hasJapanese(fullName) ? full[0] == single : full.last == single || full.first == single
    }

    /// Every query word must be found; long words may contain one typo.
    public static func matches(query: String, in haystacks: [String], typos: Bool = true) -> Bool {
        let wanted = words(query)
        guard !wanted.isEmpty else {
            let q = query.trimmingCharacters(in: .whitespaces)
            return q.isEmpty || haystacks.contains { $0.localizedStandardContains(q) }
        }
        if haystacks.contains(where: { $0.localizedStandardContains(query) }) { return true }
        let words = haystacks.map(Self.words)
        let glued = words.map { $0.joined() }
        let needle = wanted.joined()
        if needle.count >= 3, glued.contains(where: { $0.contains(needle) }) { return true }
        return wanted.allSatisfy { w in
            glued.contains { w.count >= 2 && $0.contains(w) } || words.joined().contains { candidate in
                if candidate.hasPrefix(w) { return true }
                guard typos, w.count >= 5, abs(candidate.count - w.count) <= 1 || candidate.count > w.count else { return false }
                return distance(Array(w), Array(candidate.prefix(w.count))) <= 1 || distance(Array(w), Array(candidate)) <= 1
            }
        }
    }
}
