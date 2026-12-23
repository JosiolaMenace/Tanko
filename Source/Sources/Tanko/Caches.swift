import AppKit
import CoreServices
import TankoCore

/// Calls back, a moment after things settle, when anything changes inside the library folders.
@MainActor
final class FolderWatcher {
    let paths: [String]
    private let changed: () -> Void
    private var stream: FSEventStreamRef?

    init(_ paths: [String], changed: @escaping () -> Void) {
        self.paths = paths
        self.changed = changed
        guard !paths.isEmpty else { return }
        var context = FSEventStreamContext(version: 0, info: Unmanaged.passUnretained(self).toOpaque(), retain: nil, release: nil, copyDescription: nil)
        stream = FSEventStreamCreate(nil, { _, info, _, _, _, _ in
            let watcher = Unmanaged<FolderWatcher>.fromOpaque(info!).takeUnretainedValue()
            MainActor.assumeIsolated { watcher.changed() }
        }, &context, paths as CFArray, FSEventStreamEventId(kFSEventStreamEventIdSinceNow), 2,
           FSEventStreamCreateFlags(kFSEventStreamCreateFlagWatchRoot))
        guard let stream else { return }
        FSEventStreamSetDispatchQueue(stream, .main)
        FSEventStreamStart(stream)
    }

    deinit {
        guard let stream else { return }
        FSEventStreamStop(stream)
        FSEventStreamInvalidate(stream)
        FSEventStreamRelease(stream)
    }
}

private let cacheFolder = FileManager.default.urls(for: .cachesDirectory, in: .userDomainMask)[0].appendingPathComponent("Tanko")

private func stamp(_ url: URL) -> String {
    let modified = (try? url.resourceValues(forKeys: [.contentModificationDateKey]))?.contentModificationDate
    return "\(url.path)|\(modified?.timeIntervalSince1970 ?? 0)"
}

/// Page counts and embedded metadata, read once per file.
final class ProbeStore: @unchecked Sendable {
    static let shared = ProbeStore()
    private let lock = NSLock()
    private let file = cacheFolder.appendingPathComponent("details.json")
    private var probes: [String: Probe]

    private init() {
        probes = (try? Data(contentsOf: file)).flatMap { try? JSONDecoder().decode([String: Probe].self, from: $0) } ?? [:]
    }

    func known(_ books: [Book]) -> (probes: [String: Probe], unread: [Book]) {
        let stamps = books.map { stamp($0.url) }
        lock.lock()
        defer { lock.unlock() }
        var found: [String: Probe] = [:], unread: [Book] = []
        for (book, stamp) in zip(books, stamps) { if let p = probes[stamp] { found[book.id] = p } else { unread.append(book) } }
        return (found, unread)
    }

    func read(_ books: [Book]) -> [String: Probe] {
        var found: [String: Probe] = [:]
        DispatchQueue.concurrentPerform(iterations: books.count) { i in
            // An unreadable file is remembered as empty rather than retried on every scan.
            let probe = Probe.read(books[i].url) ?? Probe(), key = stamp(books[i].url)
            lock.lock()
            found[books[i].id] = probe
            probes[key] = probe
            lock.unlock()
        }
        lock.lock()
        let data = try? JSONEncoder().encode(probes)
        lock.unlock()
        try? FileManager.default.createDirectory(at: cacheFolder, withIntermediateDirectories: true)
        try? data?.write(to: file, options: .atomic)
        return found
    }

    func bytes(_ book: Book) -> Int64 { known([book]).probes[book.id]?.bytes ?? 0 }
}

/// Cover thumbnails, kept in memory and in ~/Library/Caches.
final class CoverStore: @unchecked Sendable {
    static let shared = CoverStore()
    private let memory = NSCache<NSString, NSImage>()
    private let queue = OperationQueue()
    private let folder = cacheFolder.appendingPathComponent("covers")

    private init() {
        queue.maxConcurrentOperationCount = 3
        queue.qualityOfService = .userInitiated
        try? FileManager.default.createDirectory(at: folder, withIntermediateDirectories: true)
    }

    private func key(_ book: Book, _ page: Int) -> String { page == 0 ? book.id : "\(book.id)#\(page)" }

    func cached(_ book: Book, page: Int = 0) -> NSImage? { memory.object(forKey: key(book, page) as NSString) }

    func load(_ book: Book, page: Int = 0) async -> NSImage? {
        if let hit = cached(book, page: page) { return hit }
        return await withCheckedContinuation { done in
            queue.addOperation { done.resume(returning: self.make(book, page)) }
        }
    }

    func clear() {
        memory.removeAllObjects()
        try? FileManager.default.removeItem(at: folder)
        try? FileManager.default.createDirectory(at: folder, withIntermediateDirectories: true)
    }

    private func make(_ book: Book, _ page: Int) -> NSImage? {
        // FNV-1a: stable between launches, unlike hashValue.
        let hash = (stamp(book.url) + (page == 0 ? "" : "#\(page)")).utf8
            .reduce(UInt64(0xcbf29ce484222325)) { ($0 ^ UInt64($1)) &* 0x100000001b3 }
        let file = folder.appendingPathComponent(String(hash, radix: 16) + ".jpg")
        var image = NSImage(contentsOf: file)
        if image == nil, let cover = BookOpener.cover(of: book.url, page: page, maxPixels: 560) {
            image = NSImage(cgImage: cover, size: .zero)
            try? NSBitmapImageRep(cgImage: cover)
                .representation(using: .jpeg, properties: [.compressionFactor: 0.85])?.write(to: file)
        }
        if let image { memory.setObject(image, forKey: key(book, page) as NSString) }
        return image
    }
}
