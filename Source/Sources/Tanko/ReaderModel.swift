import AppKit
import SwiftUI
import TankoCore

/// Decodes pages in the background and keeps only the ones near the reader in memory.
@MainActor
final class PageLoader {
    private let source: PageSource
    private var images: [Int: CGImage] = [:]
    /// Content inside the empty margins, kept for the whole session: it's tiny and slow to find.
    private(set) var content: [Int: CGRect] = [:]
    private var loading: Set<Int> = []
    private var wanted: [Int] = []
    var onLoad: ((Int) -> Void)?

    init(source: PageSource) { self.source = source }

    subscript(index: Int) -> CGImage? { images[index] }

    /// `pages` is in priority order; anything else is dropped.
    func want(_ pages: [Int]) {
        wanted = pages
        for key in images.keys where !pages.contains(key) { images[key] = nil }
        pump()
    }

    private func pump() {
        for page in wanted where images[page] == nil && !loading.contains(page) {
            guard loading.count < 3 else { return }
            loading.insert(page)
            let source = UncheckedSource(value: source)
            let measured = content[page] != nil
            Task.detached(priority: .userInitiated) {
                let image = source.value.image(at: page)
                let content = measured ? nil : image.map(Margins.content(of:))
                await MainActor.run {
                    if let content { self.content[page] = content }
                    self.loading.remove(page)
                    if self.wanted.contains(page) {
                        if let image {
                            self.images[page] = image
                            self.onLoad?(page)
                        } else {
                            self.wanted.removeAll { $0 == page }  // unreadable page: don't retry forever
                        }
                    }
                    self.pump()
                }
            }
        }
    }

}

struct UncheckedSource: @unchecked Sendable { let value: PageSource }

/// Small page images for the page grid and the scrubber.
@MainActor
final class ThumbnailLoader {
    private let source: UncheckedSource
    private let images = NSCache<NSNumber, CGImage>()
    private let queue = OperationQueue()

    init(source: PageSource) {
        self.source = UncheckedSource(value: source)
        images.countLimit = 400
        queue.maxConcurrentOperationCount = 4
        queue.qualityOfService = .userInitiated
    }

    func cached(_ page: Int) -> CGImage? { images.object(forKey: page as NSNumber) }

    func load(_ page: Int) async -> CGImage? {
        if let hit = cached(page) { return hit }
        let source = source
        let image: CGImage? = await withCheckedContinuation { done in
            queue.addOperation { done.resume(returning: source.value.thumbnail(at: page, maxPixels: 320)) }
        }
        if let image { images.setObject(image, forKey: page as NSNumber) }
        return image
    }
}

@MainActor
final class ReaderModel: ObservableObject {
    enum Status { case loading, ready, failed(String) }
    enum Panel { case help, pages, goTo }

    let book: Book
    let library: LibraryStore
    @Published private(set) var status = Status.loading
    @Published private(set) var prefs: ReaderPrefs
    @Published private(set) var page = 0
    @Published private(set) var zoom: CGFloat = 1
    @Published private(set) var spreads: [[Int]] = []
    @Published var controlsVisible = true
    @Published var showEnd = false { didSet { if showEnd { words.close() } } }
    @Published var panel: Panel? { didSet { if panel != nil { words.close() } } }
    /// Something lies over the page, so the pointer is not on its words.
    var covered: Bool { showEnd || panel != nil }
    @Published private(set) var bookmarks: [Int]
    /// Text on the page can be selected, looked up and copied.
    @Published private(set) var liveText = false
    @Published private(set) var toast: String?

    private(set) var source: PageSource?
    private(set) var loader: PageLoader?
    private(set) var thumbnails: ThumbnailLoader?
    private(set) lazy var words = WordLookup(model: self)
    let title: String
    let language: String?
    private var lastTurn = Date()
    weak var canvas: ReaderCanvas?
    private var solo: Set<Int>
    private var hideControls: DispatchWorkItem?
    private var hideToast: DispatchWorkItem?
    private var pinned = false

    init(book: Book, library: LibraryStore) {
        self.book = book
        self.library = library
        prefs = library.prefs(book)
        title = library.title(book)
        language = library.info(book).language
        solo = Set(library.state(book).solo ?? [0])
        bookmarks = library.state(book).bookmarks ?? []
        let url = book.url
        Task { [weak self] in
            let result = await Task.detached(priority: .userInitiated) {
                Result { try BookOpener.open(url) }.map { Opened(source: $0) }
            }.value
            self?.opened(result)
        }
    }

    private struct Opened: @unchecked Sendable { let source: PageSource }

    private func opened(_ result: Result<Opened, Error>) {
        switch result {
        case .failure(let error):
            status = .failed(error.localizedDescription)
        case .success(let opened):
            source = opened.source
            loader = PageLoader(source: opened.source)
            thumbnails = ThumbnailLoader(source: opened.source)
            // Webtoons are recognisable by their very tall pages.
            let shapes = opened.source.sizes.map { $0.height / $0.width }.sorted()
            if !library.hasPrefs(book), shapes[shapes.count / 2] > 2.2 { prefs.mode = .strip }
            loader?.onLoad = { [weak self] in self?.canvas?.pageLoaded($0) }
            let state = library.state(book)
            page = state.finished ? 0 : min(state.page, opened.source.sizes.count - 1)
            library.update(book) {
                $0.pageCount = opened.source.sizes.count
                $0.lastOpened = Date()
                $0.finished = false
                $0.hidden = nil
                $0.page = page
            }
            lastTurn = Date()
            rebuildSpreads()
            status = .ready
            scheduleHide(after: 2.5)
        }
    }

    var pageCount: Int { source?.sizes.count ?? 0 }
    var spreadIndex: Int { spreads.firstIndex { $0.contains(page) } ?? 0 }
    var currentPages: [Int] { spreads.indices.contains(spreadIndex) ? spreads[spreadIndex] : [] }
    var isStrip: Bool { prefs.mode == .strip }

    var pageLabel: String {
        let pages = isStrip ? [page] : currentPages
        guard let first = pages.first, let last = pages.last else { return "" }
        return (first == last ? "\(first + 1)" : "\(first + 1)–\(last + 1)") + " / \(pageCount)"
    }

    private func rebuildSpreads() {
        guard let source else { return }
        spreads = Spreads.build(sizes: source.sizes, double: prefs.mode == .double, solo: solo)
    }

    // MARK: Moving

    func turn(_ delta: Int) {
        guard case .ready = status else { return }
        if showEnd {
            if delta > 0 { openNeighbour(1) } else { showEnd = false }
            return
        }
        if delta > 0 { logReading(isStrip ? 1 : currentPages.count) }
        let target = isStrip ? page + delta : spreadIndex + delta
        let count = isStrip ? pageCount : spreads.count
        if target >= count {
            showEnd = true
            markFinished()
        } else if target >= 0 {
            if delta > 0 { canvas?.rememberSpot() }
            if !isStrip { canvas?.animateTurn(delta) }
            go(to: isStrip ? target : spreads[target][0], returning: delta < 0)
        }
    }

    /// Whether turning would show anything else.
    func canTurn(_ delta: Int) -> Bool {
        guard case .ready = status else { return false }
        if showEnd { return delta < 0 || library.neighbour(of: book, 1) != nil }
        return delta > 0 || (isStrip ? page : spreadIndex) > 0
    }

    func turnPastEnd() {
        showEnd = true
        markFinished()
    }

    func go(to target: Int, returning: Bool = false) {
        guard pageCount > 0 else { return }
        showEnd = false
        words.close()
        let target = min(max(target, 0), pageCount - 1)
        page = isStrip ? target : (spreads.first { $0.contains(target) }?.first ?? target)
        recordProgress()
        canvas?.showCurrentPage(returning: returning)
        NSCursor.setHiddenUntilMouseMoves(true)
    }

    /// The canvas reports which page is in view while scrolling a strip.
    func scrolled(to newPage: Int, atEnd: Bool) {
        if newPage != page {
            if newPage > page { logReading(min(newPage - page, 3)) }
            page = newPage
            recordProgress()
        }
        if atEnd { markFinished() }
    }

    /// Time counts up to three minutes a page: beyond that, the reader has left.
    private func logReading(_ pages: Int) {
        library.log(pages: pages, seconds: min(Date().timeIntervalSince(lastTurn), 180))
        lastTurn = Date()
    }

    func close() {
        words.close()
        hideControls?.cancel()
        hideToast?.cancel()
    }

    private func recordProgress() {
        library.update(book) {
            $0.page = page
            $0.finished = false
        }
        if !isStrip && spreadIndex == spreads.count - 1 { markFinished() }
    }

    private func markFinished() { library.update(book) { $0.finished = true } }

    func openNeighbour(_ offset: Int) {
        if let next = library.neighbour(of: book, offset) { AppDelegate.shared.open(next) }
    }

    // MARK: View options

    private func change(_ message: String, _ edit: (inout ReaderPrefs) -> Void) {
        edit(&prefs)
        library.setPrefs(prefs, for: book)
        zoom = 1
        rebuildSpreads()
        if !isStrip { page = currentPages.first ?? page }
        canvas?.showCurrentPage()
        say(message)
    }

    func setMode(_ mode: ReaderPrefs.Mode) {
        let names: [ReaderPrefs.Mode: String] = [.single: "Single page", .double: "Two pages", .strip: "Long strip"]
        change(names[mode]!) { $0.mode = mode }
    }

    func toggleDirection() {
        change(prefs.rightToLeft ? "Left to right" : "Right to left") { $0.rightToLeft.toggle() }
    }

    func toggleFit() { change(prefs.fitWidth ? "Fit page" : "Fit width") { $0.fitWidth.toggle() } }

    func toggleCrop() {
        guard !isStrip else { return say("Crop works with pages, not strips") }
        change(prefs.crop == true ? "Full pages" : "Margins cropped") { $0.crop = $0.crop == true ? nil : true }
    }

    /// The visible part of each page on screen. Facing pages keep the same height, so their art still lines up.
    func visibleParts(_ pages: [Int]) -> [Int: CGRect] {
        guard prefs.crop == true, !isStrip, let loader else { return [:] }
        let known = pages.compactMap { p in loader.content[p].map { (p, $0) } }
        guard known.count == pages.count, let top = known.map(\.1.minY).min(), let bottom = known.map(\.1.maxY).max() else { return [:] }
        return Dictionary(uniqueKeysWithValues: known.map { ($0, CGRect(x: $1.minX, y: top, width: $1.width, height: bottom - top)) })
    }

    // MARK: Bookmarks, cover, panels

    var isBookmarked: Bool { (isStrip ? [page] : currentPages).contains { bookmarks.contains($0) } }

    func toggleBookmark() {
        let pages = isStrip ? [page] : currentPages
        if isBookmarked { bookmarks.removeAll { pages.contains($0) } } else { bookmarks = (bookmarks + [page]).sorted() }
        let saved = bookmarks.isEmpty ? nil : bookmarks
        library.update(book) { $0.bookmarks = saved }
        say(isBookmarked ? "Bookmarked" : "Bookmark removed")
    }

    func useAsCover(_ page: Int) {
        library.update(book) { $0.coverPage = page == 0 ? nil : page }
        say("Cover changed")
    }

    func toggle(_ new: Panel) {
        guard case .ready = status else { return }
        panel = panel == new ? nil : new
    }

    // MARK: Text

    func toggleWords() {
        guard Uyomi.shared.available else { return }
        guard words.offered else { return say("This book isn’t in Japanese") }
        words.toggle()
        say(words.on ? "Rest the pointer on a word" : "Word lookup off")
    }

    func toggleLiveText() {
        guard PageText.supported else { return say("Text recognition isn’t available on this Mac") }
        liveText.toggle()
        canvas?.liveTextChanged()
        say(liveText ? "Select text on the page" : "Text selection off")
    }

    func copyText(_ page: Int? = nil) {
        guard let loader else { return }
        let pages = page.map { [$0] } ?? (isStrip ? [self.page] : currentPages)
        let images = pages.compactMap { p in loader[p].map { (p, $0) } }
        say("Reading the text…")
        Task {
            var texts: [String] = []
            for (page, image) in images {
                if let text = await PageText.shared.analysis(of: image, key: "\(book.id)#\(page)", language: language)?.transcript, !text.isEmpty { texts.append(text) }
            }
            guard !texts.isEmpty else { return say("No text found on this page") }
            NSPasteboard.general.clearContents()
            NSPasteboard.general.setString(texts.joined(separator: "\n\n"), forType: .string)
            say("Text copied")
        }
    }

    /// Fixes misaligned spreads: makes the current first page stand alone, moving later pairs by one.
    func shiftPairing() {
        guard prefs.mode == .double, let first = currentPages.first else { return }
        if solo.contains(first) { solo.remove(first) } else { solo.insert(first) }
        let keep = page
        rebuildSpreads()
        page = spreads.first { $0.contains(keep) }?.first ?? keep
        let saved = solo.sorted()
        library.update(book) { $0.solo = saved }
        canvas?.showCurrentPage()
        say("Page pairing shifted")
    }

    func setZoom(_ value: CGFloat, around point: CGPoint? = nil) {
        let new = min(max(value, isStrip ? 0.4 : 1), 5)
        guard new != zoom else { return }
        zoom = new
        canvas?.zoomChanged(around: point)
    }

    // MARK: Copying (handy for OCR tools that watch the clipboard)

    func copyPages(_ pages: [Int]? = nil) {
        guard let loader else { return }
        var images = (pages ?? (isStrip ? [page] : currentPages)).compactMap { loader[$0] }
        guard let first = images.first else { return }
        if prefs.rightToLeft { images.reverse() }
        let height = images.map(\.height).max() ?? first.height
        let widths = images.map { $0.width * height / $0.height }
        guard let ctx = CGContext(
            data: nil, width: widths.reduce(0, +), height: height, bitsPerComponent: 8, bytesPerRow: 0,
            space: CGColorSpace(name: CGColorSpace.sRGB)!,
            bitmapInfo: CGImageAlphaInfo.noneSkipLast.rawValue) else { return }
        ctx.interpolationQuality = .high
        var x = 0
        for (image, width) in zip(images, widths) {
            ctx.draw(image, in: CGRect(x: x, y: 0, width: width, height: height))
            x += width
        }
        guard let result = ctx.makeImage() else { return }
        NSPasteboard.general.clearContents()
        NSPasteboard.general.writeObjects([NSImage(cgImage: result, size: .zero)])
        say(images.count > 1 ? "Pages copied" : "Page copied")
    }

    // MARK: Controls

    /// Controls appear only near the top or bottom edge, so they never cover art you're capturing.
    func mouseMoved(nearEdge: Bool) {
        if nearEdge {
            hideControls?.cancel()
            hideControls = nil
            if !controlsVisible { controlsVisible = true }
        } else if controlsVisible && !pinned && hideControls == nil {
            scheduleHide(after: 0.5)
        }
    }

    func toggleControls() {
        hideControls?.cancel()
        hideControls = nil
        controlsVisible.toggle()
        pinned = controlsVisible
    }

    private func scheduleHide(after delay: Double) {
        let work = DispatchWorkItem { [weak self] in
            self?.hideControls = nil
            self?.controlsVisible = false
        }
        hideControls = work
        DispatchQueue.main.asyncAfter(deadline: .now() + delay, execute: work)
    }

    func say(_ text: String) {
        hideToast?.cancel()
        toast = text
        let work = DispatchWorkItem { [weak self] in self?.toast = nil }
        hideToast = work
        DispatchQueue.main.asyncAfter(deadline: .now() + 1.1, execute: work)
    }

    // MARK: Keyboard

    /// Returns true if the key was used. Letters only (no digits/brackets) so it works on AZERTY etc.
    func handleKey(_ event: NSEvent) -> Bool {
        guard event.modifierFlags.intersection([.command, .control, .option]).isEmpty else { return false }
        // The page number field and the page grid use the keyboard themselves; only Esc closes them.
        if panel == .goTo && event.keyCode != 53 { return false }
        if panel == .pages, ![53, 51].contains(event.keyCode), !["t", "b"].contains(event.charactersIgnoringModifiers?.lowercased()) { return false }
        guard case .ready = status else {
            guard [53, 51].contains(event.keyCode) else { return false }
            AppDelegate.shared.closeBook()
            return true
        }
        let forward = prefs.rightToLeft ? -1 : 1
        switch event.keyCode {
        case 53:  // esc
            if panel != nil { panel = nil }
            else if words.shown != nil { words.close() }
            else if showEnd { showEnd = false }
            else if AppDelegate.shared.window.isImmersive { AppDelegate.shared.window.toggleImmersive() }
            else { AppDelegate.shared.closeBook() }
        case 123: isStrip ? turn(-1) : turn(-forward)     // left
        case 124: isStrip ? turn(1) : turn(forward)       // right
        case 125: canvas?.step(1, amount: 0.25)           // down
        case 126: canvas?.step(-1, amount: 0.25)          // up
        case 49: canvas?.step(event.modifierFlags.contains(.shift) ? -1 : 1, amount: 0.85)  // space
        case 121, 36: canvas?.step(1, amount: 0.85)       // page down, return
        case 116: canvas?.step(-1, amount: 0.85)          // page up
        case 115: go(to: 0)                               // home
        case 119: go(to: pageCount - 1)                   // end
        case 51: AppDelegate.shared.closeBook()           // backspace
        default:
            switch event.charactersIgnoringModifiers?.lowercased() {
            case "f": AppDelegate.shared.window.toggleImmersive()
            case "d": setMode(prefs.mode == .double ? .single : .double)
            case "v": setMode(isStrip ? .double : .strip)
            case "r": toggleDirection()
            case "w": toggleFit()
            case "s": shiftPairing()
            case "n": openNeighbour(1)
            case "p": openNeighbour(-1)
            case "h", "?": toggle(.help)
            case "t": toggle(.pages)
            case "g": toggle(.goTo)
            case "b": toggleBookmark()
            case "c": toggleCrop()
            case "l": toggleLiveText()
            case "u": toggleWords()
            case "a" where words.shown != nil: words.addToAnki()
            case "+", "=": setZoom(zoom * 1.25)
            case "-": setZoom(zoom / 1.25)
            case "0", "z": setZoom(1)
            default: return false
            }
        }
        return true
    }
}
