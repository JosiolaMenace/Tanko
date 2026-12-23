import CoreGraphics
import Foundation

/// Facts read from inside a file: page count and ComicInfo.xml (written by many manga tools).
public struct Probe: Codable, Equatable, Sendable {
    public var pages = 0
    public var bytes: Int64 = 0
    public var series: String?, title: String?, language: String?
    public var number: Double?, year: Int?
    public var artists: [String] = []
    public var rightToLeft: Bool?

    public init() {}

    /// Opens the file but doesn't extract pages. Call off the main thread.
    public static func read(_ url: URL) -> Probe? {
        var probe = Probe()
        var isDir: ObjCBool = false
        guard FileManager.default.fileExists(atPath: url.path, isDirectory: &isDir) else { return nil }
        if isDir.boolValue {
            let files = Formats.imageFiles(in: url)
            probe.pages = files.count
            probe.bytes = files.reduce(0) { $0 + Int64((try? $1.resourceValues(forKeys: [.fileSizeKey]))?.fileSize ?? 0) }
            if let data = try? Data(contentsOf: url.appendingPathComponent("ComicInfo.xml")) { probe.apply(comicInfo: data) }
            return probe
        }
        probe.bytes = Int64((try? url.resourceValues(forKeys: [.fileSizeKey]))?.fileSize ?? 0)
        if url.pathExtension.lowercased() == "pdf" {
            guard let pdf = CGPDFDocument(url as CFURL) else { return nil }
            probe.pages = pdf.numberOfPages
            return probe
        }
        do {
            try Archive.forEachFile(in: url) { _, name, read in
                if Formats.isPage(name) { probe.pages += 1 }
                if (name as NSString).lastPathComponent.lowercased() == "comicinfo.xml" {
                    var data = Data()
                    try read { if data.count < 1 << 20 { data.append(contentsOf: $0) } }
                    probe.apply(comicInfo: data)
                }
                return true
            }
        } catch { return nil }
        return probe
    }

    public mutating func apply(comicInfo data: Data) {
        guard let root = (try? XMLDocument(data: data, options: .nodeLoadExternalEntitiesNever))?.rootElement() else { return }
        func text(_ name: String) -> String? {
            let value = root.elements(forName: name).first?.stringValue?.trimmingCharacters(in: .whitespacesAndNewlines)
            return value?.isEmpty == false ? value : nil
        }
        series = text("Series")
        title = text("Title")
        number = (text("Volume") ?? text("Number")).flatMap(Double.init)
        // Some tools put the year in Volume.
        if let n = number, n >= 1900 { number = text("Number").flatMap(Double.init) }
        year = text("Year").flatMap { Int($0) }
        language = text("LanguageISO").map { String($0.prefix(2)).lowercased() }
        var seen = Set<String>()
        artists = [text("Penciller"), text("Writer")].compactMap { $0 }.flatMap(NameParser.people).filter { seen.insert($0).inserted }
        switch text("Manga") {
        case "YesAndRightToLeft": rightToLeft = true
        case "No": rightToLeft = false
        default: break
        }
    }
}

/// EPUB comics: images in the order the book's spine shows them.
enum EPUB {
    private static func isText(_ name: String) -> Bool {
        ["opf", "xhtml", "html", "htm", "xml"].contains((name as NSString).pathExtension.lowercased())
    }

    static func collect(_ name: String, _ read: ((UnsafeRawBufferPointer) throws -> Void) throws -> Void,
                        into texts: inout [String: Data]) throws -> Bool {
        guard isText(name) else { return false }
        var data = Data()
        try read { if data.count < 4 << 20 { data.append(contentsOf: $0) } }
        texts[name] = data
        return true
    }

    /// Image paths in reading order, and how many spine pages have no image.
    static func images(_ texts: [String: Data]) -> (paths: [String], textPages: Int) {
        guard let opf = texts.keys.first(where: { $0.lowercased().hasSuffix(".opf") }),
              let package = (try? XMLDocument(data: texts[opf]!, options: .nodeLoadExternalEntitiesNever))?.rootElement()
        else { return ([], 0) }
        func all(_ element: XMLElement, _ name: String) -> [XMLElement] {
            (element.children ?? []).compactMap { $0 as? XMLElement }.flatMap { ($0.localName == name ? [$0] : []) + all($0, name) }
        }
        var hrefs: [String: String] = [:]
        for item in all(package, "item") {
            if let id = item.attribute(forName: "id")?.stringValue, let href = item.attribute(forName: "href")?.stringValue { hrefs[id] = href }
        }
        var paths: [String] = [], textPages = 0
        for ref in all(package, "itemref") {
            guard let href = ref.attribute(forName: "idref")?.stringValue.flatMap({ hrefs[$0] }) else { continue }
            let page = resolve(href, from: opf)
            if Formats.isPage(page) { paths.append(page); continue }
            guard let data = texts[page] else { continue }
            let html = String(decoding: data, as: UTF8.self)
            let found = html.matches(of: /<(?:img|image)\b[^>]*?(?:src|xlink:href|href)\s*=\s*["']([^"']+)["']/.ignoresCase())
                .map { resolve(String($0.1), from: page) }.filter(Formats.isPage)
            if found.isEmpty { textPages += 1 }
            for path in found where !paths.contains(path) { paths.append(path) }
        }
        return (paths, textPages)
    }

    private static func resolve(_ href: String, from file: String) -> String {
        var parts = file.split(separator: "/").dropLast().map(String.init)
        for piece in (href.removingPercentEncoding ?? href).split(separator: "/") {
            if piece == ".." { _ = parts.popLast() } else if piece != "." { parts.append(String(piece)) }
        }
        return parts.joined(separator: "/")
    }

    private static let lock = NSLock()
    private static var verdicts: [String: Bool] = [:]

    /// Novels are EPUBs too; only picture books belong in the library.
    static func isComic(_ url: URL) -> Bool {
        let modified = (try? url.resourceValues(forKeys: [.contentModificationDateKey]))?.contentModificationDate
        let key = "\(url.path)|\(modified?.timeIntervalSince1970 ?? 0)"
        lock.lock()
        let known = verdicts[key]
        lock.unlock()
        if let known { return known }
        var texts: [String: Data] = [:]
        try? Archive.forEachFile(in: url) { _, name, read in _ = try collect(name, read, into: &texts); return true }
        let (paths, textPages) = images(texts)
        let verdict = paths.count >= 3 && textPages * 3 < paths.count
        lock.lock()
        verdicts[key] = verdict
        lock.unlock()
        return verdict
    }
}
