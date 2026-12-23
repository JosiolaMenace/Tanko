import Foundation

public struct Book: Identifiable, Hashable, Sendable {
    public let url: URL
    public let title: String
    /// The library folder this was found in, and the folders between it and the book.
    public let root: String
    public let folders: [String]
    public var id: String { url.path }

    public init(url: URL, root: URL?) {
        let url = url.standardizedFileURL, parent = url.deletingLastPathComponent()
        self.url = url
        title = Formats.isBookFile(url) ? url.deletingPathExtension().lastPathComponent : url.lastPathComponent
        let base = root?.standardizedFileURL.path ?? parent.path
        self.root = base
        folders = parent.path.hasPrefix(base + "/")
            ? parent.path.dropFirst(base.count + 1).split(separator: "/").map(String.init) : []
    }

    public static func == (a: Book, b: Book) -> Bool { a.url == b.url }
    public func hash(into hasher: inout Hasher) { hasher.combine(url) }
}

public enum Spreads {
    /// Groups pages for two-page view. Landscape pages and `solo` pages stand alone.
    public static func build(sizes: [CGSize], double: Bool, solo: Set<Int>) -> [[Int]] {
        guard double else { return sizes.indices.map { [$0] } }
        func alone(_ i: Int) -> Bool { solo.contains(i) || sizes[i].width > sizes[i].height }
        var result: [[Int]] = []
        var i = 0
        while i < sizes.count {
            if !alone(i), i + 1 < sizes.count, !alone(i + 1) {
                result.append([i, i + 1])
                i += 2
            } else {
                result.append([i])
                i += 1
            }
        }
        return result
    }
}

public enum Scanner {
    /// Finds every book under `root`: archives, PDFs, and folders that directly contain images.
    public static func books(in root: URL) -> [Book] {
        var found: [Book] = []
        scan(root.standardizedFileURL, root: root.standardizedFileURL, into: &found)
        return found.sorted { Formats.naturalOrder($0.id, $1.id) }
    }

    private static func scan(_ folder: URL, root: URL, into found: inout [Book]) {
        let items = (try? FileManager.default.contentsOfDirectory(
            at: folder, includingPropertiesForKeys: [.isDirectoryKey, .isPackageKey],
            options: .skipsHiddenFiles)) ?? []
        var hasImages = false
        for item in items {
            let info = try? item.resourceValues(forKeys: [.isDirectoryKey, .isPackageKey])
            if info?.isDirectory == true {
                if info?.isPackage != true && item.lastPathComponent != "__MACOSX" {
                    scan(item, root: root, into: &found)
                }
            } else if Formats.isBookFile(item) {
                if item.pathExtension.lowercased() != "epub" || EPUB.isComic(item) { found.append(Book(url: item, root: root)) }
            } else if Formats.isPage(item.path) {
                hasImages = true
            }
        }
        if hasImages { found.append(Book(url: folder, root: root)) }
    }
}
