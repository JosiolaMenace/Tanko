import CoreGraphics
import Foundation
import ImageIO
import UniformTypeIdentifiers

public enum Formats {
    public static let images: Set<String> = [
        "jpg", "jpeg", "png", "webp", "gif", "bmp", "tif", "tiff", "avif", "heic", "heif", "jxl",
    ]
    public static let archives: Set<String> = ["cbz", "zip", "cbr", "rar", "cb7", "7z", "cbt", "tar", "epub"]

    public static func isBookFile(_ url: URL) -> Bool {
        let ext = url.pathExtension.lowercased()
        return ext == "pdf" || archives.contains(ext)
    }

    public static func isPage(_ path: String) -> Bool {
        let url = URL(fileURLWithPath: path)
        return images.contains(url.pathExtension.lowercased())
            && !url.lastPathComponent.hasPrefix(".") && !path.contains("__MACOSX")
    }

    public static func naturalOrder(_ a: String, _ b: String) -> Bool {
        a.localizedStandardCompare(b) == .orderedAscending
    }

    static func imageFiles(in folder: URL) -> [URL] {
        let files = (try? FileManager.default.contentsOfDirectory(
            at: folder, includingPropertiesForKeys: nil, options: .skipsHiddenFiles)) ?? []
        return files.filter { isPage($0.path) }
            .sorted { naturalOrder($0.lastPathComponent, $1.lastPathComponent) }
    }
}

/// The pages of one open book. `image(at:)` is safe to call from any thread.
public protocol PageSource: AnyObject {
    var sizes: [CGSize] { get }
    func image(at index: Int) -> CGImage?
    func thumbnail(at index: Int, maxPixels: Int) -> CGImage?
}

public enum BookOpener {
    /// Slow (extracts archives); call off the main thread.
    public static func open(_ url: URL) throws -> PageSource {
        var isDir: ObjCBool = false
        guard FileManager.default.fileExists(atPath: url.path, isDirectory: &isDir) else {
            throw BookError.unreadable("It may have been moved or deleted.")
        }
        if isDir.boolValue { return try ImagePages(files: Formats.imageFiles(in: url), temporary: nil) }
        if url.pathExtension.lowercased() == "pdf" { return try PDFPages(url: url) }

        let folder = try TemporaryFolder()
        var pages: [(name: String, file: URL)] = []
        var texts: [String: Data] = [:]
        let isEPUB = url.pathExtension.lowercased() == "epub"
        try Archive.forEachFile(in: url) { index, name, read in
            guard Formats.isPage(name) else {
                if isEPUB { _ = try EPUB.collect(name, read, into: &texts) }
                return true
            }
            // Named by index, never by the archive's own path, so nothing can escape the folder.
            let file = folder.url.appendingPathComponent("\(index)")
            FileManager.default.createFile(atPath: file.path, contents: nil)
            let handle = try FileHandle(forWritingTo: file)
            defer { try? handle.close() }
            try read { try handle.write(contentsOf: $0) }
            pages.append((name, file))
            return true
        }
        pages.sort { Formats.naturalOrder($0.name, $1.name) }
        if isEPUB {
            let order = Dictionary(EPUB.images(texts).paths.enumerated().map { ($1, $0) }, uniquingKeysWith: min)
            let shown = pages.filter { order[$0.name] != nil }
            if !shown.isEmpty { pages = shown.sorted { order[$0.name]! < order[$1.name]! } }
        }
        return try ImagePages(files: pages.map(\.file), temporary: folder)
    }

    /// Small cover image, without extracting the whole book.
    public static func cover(of url: URL, page: Int = 0, maxPixels: Int) -> CGImage? {
        var isDir: ObjCBool = false
        guard FileManager.default.fileExists(atPath: url.path, isDirectory: &isDir) else { return nil }
        if isDir.boolValue {
            let files = Formats.imageFiles(in: url)
            return (files.indices.contains(page) ? files[page] : files.first)
                .flatMap { CGImageSourceCreateWithURL($0 as CFURL, nil) }
                .flatMap { decode($0, maxPixels: maxPixels) }
        }
        if url.pathExtension.lowercased() == "pdf" {
            return (try? PDFPages(url: url)).flatMap { $0.render(min(page, $0.sizes.count - 1), maxPixels: CGFloat(maxPixels)) }
        }
        var names: [(index: Int, name: String)] = []
        var texts: [String: Data] = [:]
        let isEPUB = url.pathExtension.lowercased() == "epub"
        try? Archive.forEachFile(in: url) { index, name, read in
            if Formats.isPage(name) { names.append((index, name)) } else if isEPUB { _ = try EPUB.collect(name, read, into: &texts) }
            return true
        }
        if isEPUB, case let paths = EPUB.images(texts).paths, !paths.isEmpty {
            names = paths.compactMap { path in names.first { $0.name == path } }
        } else {
            names.sort { Formats.naturalOrder($0.name, $1.name) }
        }
        guard let first = names.indices.contains(page) ? names[page] : names.first else { return nil }
        var data = Data()
        try? Archive.forEachFile(in: url) { index, _, read in
            guard index == first.index else { return true }
            try read { data.append(contentsOf: $0) }
            return false
        }
        return CGImageSourceCreateWithData(data as CFData, nil).flatMap { decode($0, maxPixels: maxPixels) }
    }
}

func decode(_ source: CGImageSource, maxPixels: Int) -> CGImage? {
    CGImageSourceCreateThumbnailAtIndex(source, 0, [
        kCGImageSourceCreateThumbnailFromImageAlways: true,
        kCGImageSourceCreateThumbnailWithTransform: true,
        kCGImageSourceShouldCacheImmediately: true,
        kCGImageSourceThumbnailMaxPixelSize: maxPixels,
    ] as CFDictionary)
}

/// Extracted pages live here while the book is open and are deleted with it.
final class TemporaryFolder {
    let url: URL
    private static let base = FileManager.default.temporaryDirectory.appendingPathComponent("Tanko")

    init() throws {
        url = Self.base.appendingPathComponent("\(getpid())/\(UUID().uuidString)")
        try FileManager.default.createDirectory(at: url, withIntermediateDirectories: true)
    }

    deinit { try? FileManager.default.removeItem(at: url) }

    /// Removes folders left behind by processes that no longer exist.
    static func removeStale() {
        let entries = (try? FileManager.default.contentsOfDirectory(at: base, includingPropertiesForKeys: nil)) ?? []
        for entry in entries {
            guard let pid = Int32(entry.lastPathComponent), pid != getpid() else { continue }
            if kill(pid, 0) != 0 && errno == ESRCH { try? FileManager.default.removeItem(at: entry) }
        }
    }
}

public func cleanUpTemporaryFiles() { TemporaryFolder.removeStale() }

final class ImagePages: PageSource {
    let sizes: [CGSize]
    private let files: [URL]
    private let temporary: TemporaryFolder?

    init(files: [URL], temporary: TemporaryFolder?) throws {
        guard !files.isEmpty else { throw BookError.noPages }
        self.files = files
        self.temporary = temporary
        var sizes = [CGSize](repeating: CGSize(width: 2, height: 3), count: files.count)
        sizes.withUnsafeMutableBufferPointer { out in
            let out = UncheckedBox(out)
            DispatchQueue.concurrentPerform(iterations: files.count) { i in
                if let size = Self.pixelSize(files[i]) { out.value[i] = size }
            }
        }
        self.sizes = sizes
    }

    private struct UncheckedBox<T>: @unchecked Sendable {
        let value: T
        init(_ value: T) { self.value = value }
    }

    private static func pixelSize(_ url: URL) -> CGSize? {
        guard let source = CGImageSourceCreateWithURL(url as CFURL, nil),
              let info = CGImageSourceCopyPropertiesAtIndex(source, 0, nil) as? [CFString: Any],
              let w = info[kCGImagePropertyPixelWidth] as? CGFloat,
              let h = info[kCGImagePropertyPixelHeight] as? CGFloat, w > 0, h > 0 else { return nil }
        let orientation = info[kCGImagePropertyOrientation] as? Int ?? 1
        return orientation >= 5 ? CGSize(width: h, height: w) : CGSize(width: w, height: h)
    }

    func image(at index: Int) -> CGImage? {
        guard let source = CGImageSourceCreateWithURL(files[index] as CFURL, nil) else { return nil }
        let size = sizes[index]
        let longest = max(size.width, size.height)
        // Keep full detail (OCR benefits), but cap huge scans. Tall webtoon strips are left alone.
        let isTallStrip = size.height > size.width * 3
        return decode(source, maxPixels: Int(isTallStrip ? longest : min(longest, 4096)))
    }

    func thumbnail(at index: Int, maxPixels: Int) -> CGImage? {
        CGImageSourceCreateWithURL(files[index] as CFURL, nil).flatMap { decode($0, maxPixels: maxPixels) }
    }
}

final class PDFPages: PageSource {
    let sizes: [CGSize]
    private let document: CGPDFDocument
    private let lock = NSLock()

    init(url: URL) throws {
        guard let document = CGPDFDocument(url as CFURL) else {
            throw BookError.unreadable("The PDF appears to be damaged.")
        }
        guard document.isUnlocked else { throw BookError.unreadable("The PDF is password-protected.") }
        guard document.numberOfPages > 0 else { throw BookError.noPages }
        self.document = document
        sizes = (1...document.numberOfPages).map { n in
            guard let page = document.page(at: n) else { return CGSize(width: 2, height: 3) }
            let box = page.getBoxRect(.cropBox).size
            guard box.width > 0, box.height > 0 else { return CGSize(width: 2, height: 3) }
            return page.rotationAngle % 180 == 0 ? box : CGSize(width: box.height, height: box.width)
        }
    }

    func image(at index: Int) -> CGImage? { render(index, maxPixels: 3000) }
    func thumbnail(at index: Int, maxPixels: Int) -> CGImage? { render(index, maxPixels: CGFloat(maxPixels)) }

    func render(_ index: Int, maxPixels: CGFloat) -> CGImage? {
        lock.lock()
        defer { lock.unlock() }
        guard let page = document.page(at: index + 1) else { return nil }
        let size = sizes[index]
        let scale = maxPixels / max(size.width, size.height)
        let w = Int(size.width * scale), h = Int(size.height * scale)
        guard w > 0, h > 0, let ctx = CGContext(
            data: nil, width: w, height: h, bitsPerComponent: 8, bytesPerRow: 0,
            space: CGColorSpace(name: CGColorSpace.sRGB)!,
            bitmapInfo: CGImageAlphaInfo.noneSkipLast.rawValue) else { return nil }
        ctx.setFillColor(CGColor(gray: 1, alpha: 1))
        ctx.fill(CGRect(x: 0, y: 0, width: w, height: h))
        ctx.interpolationQuality = .high
        ctx.scaleBy(x: scale, y: scale)
        // getDrawingTransform handles rotation and crop offset; it never upscales, so we scale above.
        ctx.concatenate(page.getDrawingTransform(
            .cropBox, rect: CGRect(origin: .zero, size: size), rotate: 0, preserveAspectRatio: true))
        ctx.drawPDFPage(page)
        return ctx.makeImage()
    }
}
