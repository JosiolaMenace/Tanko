import CArchive
import Foundation

public enum BookError: LocalizedError {
    case unreadable(String)
    case noPages

    public var errorDescription: String? {
        switch self {
        case .unreadable(let why): return "This file couldn’t be opened. \(why)"
        case .noPages: return "No pages were found in this file."
        }
    }
}

/// Streams entries out of zip / rar / 7z / tar archives using the system libarchive.
enum Archive {
    private static let okay: Int32 = 0, eof: Int32 = 1, warn: Int32 = -20

    // Without a UTF-8 locale libarchive can't return non-ASCII names (e.g. Japanese ones).
    private static let localeReady: Void = { _ = setlocale(LC_CTYPE, "en_US.UTF-8") }()

    /// Calls `body` for each regular file. `read` streams that entry's data; return false to stop.
    static func forEachFile(
        in url: URL,
        _ body: (_ index: Int, _ name: String, _ read: ((UnsafeRawBufferPointer) throws -> Void) throws -> Void) throws -> Bool
    ) throws {
        _ = localeReady
        guard let a = archive_read_new() else { throw BookError.unreadable("Out of memory.") }
        defer { archive_read_free(a) }
        archive_read_support_filter_all(a)
        archive_read_support_format_all(a)

        func failure() -> BookError {
            .unreadable(archive_error_string(a).map { String(cString: $0) } ?? "Unknown archive error.")
        }
        guard archive_read_open_filename(a, url.path, 1 << 18) == okay else { throw failure() }

        let buffer = UnsafeMutableRawBufferPointer.allocate(byteCount: 1 << 18, alignment: 16)
        defer { buffer.deallocate() }
        var entry: OpaquePointer?
        var index = -1
        while true {
            let status = archive_read_next_header(a, &entry)
            if status == eof { return }
            guard status >= warn, let entry else { throw failure() }
            index += 1
            guard archive_entry_filetype(entry) & S_IFMT != S_IFDIR else { continue }
            let keepGoing = try body(index, name(of: entry, fallback: index)) { sink in
                while true {
                    let n = archive_read_data(a, buffer.baseAddress, buffer.count)
                    if n == 0 { break }
                    guard n > 0 else { throw failure() }
                    try sink(UnsafeRawBufferPointer(start: buffer.baseAddress, count: n))
                }
            }
            if !keepGoing { return }
        }
    }

    private static func name(of entry: OpaquePointer, fallback: Int) -> String {
        guard let raw = archive_entry_pathname(entry) ?? archive_entry_pathname_utf8(entry) else {
            return "\(fallback)"
        }
        if let utf8 = String(validatingUTF8: raw) { return utf8 }
        let data = Data(bytes: raw, count: strlen(raw))
        return String(data: data, encoding: .shiftJIS)
            ?? String(data: data, encoding: .isoLatin1) ?? "\(fallback)"
    }
}
