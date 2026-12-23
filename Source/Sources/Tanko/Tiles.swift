import SwiftUI
import TankoCore

/// The book in progress, laid out as a manga panel split by the icon's slanted gutter.
struct ContinuePanel: View {
    let book: Book
    @ObservedObject var library: LibraryStore
    @State private var hovering = false
    private let height: CGFloat = 236, gutter: CGFloat = 7

    private var state: BookState { library.state(book) }

    var body: some View {
        let work = library.work(of: book)
        Button { AppDelegate.shared.open(book) } label: {
            GeometryReader { geo in
                let split = geo.size.width * 0.66, lean = height * Theme.lean
                let edge = { (dx: CGFloat) in
                    Path { p in
                        p.addLines([CGPoint(x: split + dx, y: 0), CGPoint(x: geo.size.width, y: 0),
                                    CGPoint(x: geo.size.width, y: height), CGPoint(x: split - lean + dx, y: height)])
                        p.closeSubpath()
                    }
                }
                ZStack(alignment: .topLeading) {
                    edge(0).fill(Theme.line)
                    edge(gutter).fill(Theme.red)
                    details(work).frame(width: split - lean - 28, height: height, alignment: .leading).padding(.leading, 28)
                    CoverView(book: book, library: library)
                        .frame(width: 132, height: 191).border(Theme.ink, width: 2)
                        .rotationEffect(.degrees(hovering ? 0 : 3))
                        .position(x: (split - lean / 2 + geo.size.width) / 2, y: height / 2)
                }
            }
            .frame(height: height)
            .clipShape(.rect)
            .overlay { Rectangle().strokeBorder(Theme.line, lineWidth: 3) }
            .contentShape(.rect)
        }
        .buttonStyle(.plain)
        .onHover { over in withAnimation(.easeOut(duration: 0.15)) { hovering = over } }
        .contextMenu { BookMenu(book: book, library: library, inProgress: true) }
        .accessibilityLabel("\(state.started ? "Continue" : "Read") \(library.title(book)), page \(state.page + 1) of \(state.pageCount)")
    }

    private func details(_ work: Work) -> some View {
        VStack(alignment: .leading, spacing: 0) {
            Text(state.started ? "Continue reading" : "Up next").font(.system(size: 13, weight: .semibold)).foregroundStyle(Theme.secondary)
            Text(work.title).font(.system(size: 32, weight: .heavy)).lineLimit(2).minimumScaleFactor(0.7)
                .foregroundStyle(Theme.line).padding(.top, 6)
            Text(([library.detail(book)] + work.artists.prefix(2)).joined(separator: " · "))
                .font(.system(size: 13)).foregroundStyle(Theme.secondary).lineLimit(1).padding(.top, 4)
            Spacer()
            if state.started {
                Text("Page \(state.page + 1) of \(state.pageCount)")
                    .font(.system(size: 13, weight: .medium).monospacedDigit()).foregroundStyle(Theme.line)
                ProgressLine(value: state.progress).frame(maxWidth: 260).padding(.top, 8)
            }
        }
        .padding(.vertical, 26)
    }
}

struct EmptyPanels: View {
    var body: some View {
        Canvas { ctx, size in
            let w = size.width, h = size.height, y0 = h * 0.56, y1 = h * 0.56 - w * Theme.rise
            let mid = w * 0.55, midY = y0 + (y1 - y0) * 0.55, foot = mid - (h - midY) * Theme.lean
            var red = Path()
            red.addLines([CGPoint(x: mid, y: midY), CGPoint(x: w, y: y1), CGPoint(x: w, y: h), CGPoint(x: foot, y: h)])
            ctx.fill(red, with: .color(Theme.red))
            var gutters = Path()
            gutters.move(to: CGPoint(x: 0, y: y0)); gutters.addLine(to: CGPoint(x: w, y: y1))
            gutters.move(to: CGPoint(x: mid, y: midY)); gutters.addLine(to: CGPoint(x: foot, y: h))
            ctx.stroke(gutters, with: .color(Theme.line), lineWidth: 8)
            ctx.stroke(Path(CGRect(origin: .zero, size: size).insetBy(dx: 2.5, dy: 2.5)), with: .color(Theme.line), lineWidth: 5)
        }
        .accessibilityHidden(true)
    }
}

/// Everything that can be done to one book, wherever it appears.
struct BookMenu: View {
    let book: Book
    let library: LibraryStore
    var inProgress = false

    var body: some View {
        let state = library.state(book), work = library.work(of: book)
        Button("Read") { AppDelegate.shared.open(book) }
        if state.started || state.finished {
            Button("Read from the Beginning") {
                library.update(book) { $0.page = 0; $0.finished = false }
                AppDelegate.shared.open(book)
            }
        }
        Divider()
        if !state.finished { Button("Mark as Read") { library.markRead([book], true) } }
        if state.finished || state.lastOpened != nil { Button("Mark as Unread") { library.markRead([book], false) } }
        if let edition = work.editions.first(where: { $0.books.contains(book) }), let i = edition.books.firstIndex(of: book), i > 0,
           edition.books[..<i].contains(where: { !library.state($0).finished }) {
            Button("Mark All Before This as Read") { library.markRead(Array(edition.books[..<i]), true) }
        }
        if inProgress {
            Button("Go to Series") { AppDelegate.shared.state.show(.work(work.id)) }
            Button("Remove from Continue Reading") { library.update(book) { $0.hidden = true } }
        }
        Divider()
        if state.coverPage != nil { Button("Use First Page as Cover") { library.update(book) { $0.coverPage = nil } } }
        Button("Show in Finder") { NSWorkspace.shared.activateFileViewerSelecting([book.url]) }
        if library.isLooseFile(book) { Button("Remove from Library") { library.removeFile(book) } }
    }
}

struct BookTile: View {
    let book: Book
    @ObservedObject var library: LibraryStore
    /// Name the series too, when the tile stands outside its own page.
    var full = false
    var inProgress = false

    var body: some View {
        let state = library.state(book), info = library.info(book), work = library.work(of: book), label = library.label(book)
        let place = state.finished ? "Read"
            : state.started && state.pageCount > 0 ? "Page \(state.page + 1) of \(state.pageCount)"
            : info.pages.flatMap { $0 > 0 ? "\($0) pages" : nil } ?? "Not started"
        let own = info.number != nil && !label.contains(info.subtitle) ? info.subtitle : ""
        Button { AppDelegate.shared.open(book) } label: {
            Tile(book: book, library: library, title: full ? work.title : label,
                 subtitle: full ? (label == work.title ? place : "\(library.detail(book)) · \(place)") : own.isEmpty ? place : "\(own) · \(place)",
                 progress: state.progress, finished: state.finished, stacked: false,
                 marked: state.bookmarks?.isEmpty == false)
        }
        .buttonStyle(.plain)
        .contextMenu { BookMenu(book: book, library: library, inProgress: inProgress) }
    }
}

struct WorkTile: View {
    let work: Work
    /// Only the books in the folder being shown; nil for all.
    var only: [Book]?
    @ObservedObject var library: LibraryStore

    var body: some View {
        let books = only ?? work.books, edition = library.currentEdition(work)
        let shown = only.map { $0[0] } ?? edition.books[0]
        if work.books.count == 1 {
            BookTile(book: work.books[0], library: library, full: true)
                .contextMenu { WorkMenu(work: work, library: library); Divider(); BookMenu(book: work.books[0], library: library) }
        } else {
            let read = library.readCount(edition), done = library.status(work) == .finished
            Button { AppDelegate.shared.state.show(.work(work.id)) } label: {
                Tile(book: shown, library: library, title: work.title, subtitle: summary(books, read),
                     progress: Double(read) / Double(max(library.volumeCount(edition), 1)), finished: done, stacked: true,
                     favourite: library.isFavourite(work))
            }
            .buttonStyle(.plain)
            .contextMenu { WorkMenu(work: work, library: library) }
        }
    }

    private func summary(_ books: [Book], _ read: Int) -> String {
        let editions = only == nil ? work.editions : work.editions.filter { e in books.contains { e.books.contains($0) } }
        if books.count == 1 { return library.detail(books[0]) }
        let whole = editions.reduce(0) { $0 + $1.books.count } == books.count
        let count = whole ? editions.map(library.volumeCount).max() ?? books.count : books.count
        let languages = editions.compactMap { $0.language?.uppercased() }
        return ["\(count) volume\(count == 1 ? "" : "s")", languages.count > 1 ? languages.joined(separator: " + ") : nil, read > 0 ? "\(read) read" : nil]
            .compactMap { $0 }.joined(separator: " · ")
    }
}

struct WorkMenu: View {
    let work: Work
    let library: LibraryStore

    var body: some View {
        let next = library.nextToRead(library.currentEdition(work))
        Button("Read \(library.label(next))") { AppDelegate.shared.open(next) }
        Button(library.isFavourite(work) ? "Remove from Favourites" : "Add to Favourites") { library.toggleFavourite(work) }
        Divider()
        Button("Mark All as Read") { library.markRead(work.books, true) }
        Button("Mark All as Unread") { library.markRead(work.books, false) }
        Divider()
        Button("Edit Info…") { AppDelegate.shared.state.sheet = .edit(work.id) }
        Button("Combine with Another Series…") { AppDelegate.shared.state.sheet = .combine(work.id) }
        if work.groups.count > 1 {
            Menu("Separate") {
                ForEach(work.groups, id: \.self) { g in Button(library.groupName(g, in: work)) { library.separate(g, from: work) } }
            }
        }
        Divider()
        Button("Show in Finder") { NSWorkspace.shared.activateFileViewerSelecting([work.books[0].url]) }
    }
}

struct Tile: View {
    let book: Book
    @ObservedObject var library: LibraryStore
    let title: String, subtitle: String, progress: Double, finished: Bool, stacked: Bool
    var favourite = false, marked = false
    @State private var hovering = false

    var body: some View {
        VStack(alignment: .leading, spacing: 4) {
            CoverView(book: book, library: library)
                .aspectRatio(0.69, contentMode: .fit)
                .border(Theme.line.opacity(0.9), width: 1.5)
                .overlay(alignment: .topLeading) { if marked { Ribbon().frame(width: 11, height: 22).padding(.leading, 10) } }
                .overlay(alignment: .bottomTrailing) {
                    if favourite {
                        Image(systemName: "star.fill").font(.system(size: 10)).foregroundStyle(.white)
                            .padding(5).background(Theme.red).padding(1.5).accessibilityLabel("Favourite")
                    }
                }
                .overlay(alignment: .topTrailing) { if finished { ReadSeal().offset(x: 5, y: -6) } }
                .background {
                    // A series shows the edge of its next volume; hovering slides out a red one.
                    Rectangle().fill(hovering ? Theme.red : Theme.background)
                        .overlay { if stacked || hovering { Rectangle().strokeBorder(hovering ? Theme.red : Theme.line.opacity(0.9), lineWidth: 1.5) } }
                        .offset(x: stacked || hovering ? 6 : 0, y: stacked || hovering ? -6 : 0)
                }
            ProgressLine(value: progress).opacity(progress > 0 && !finished ? 1 : 0).padding(.top, 4)
            Text(title).font(.system(size: 13, weight: .semibold)).foregroundStyle(Theme.line).lineLimit(2)
            Text(subtitle).font(.system(size: 11)).foregroundStyle(Theme.secondary).lineLimit(2)
        }
        .multilineTextAlignment(.leading)
        .contentShape(.rect)
        .onHover { over in withAnimation(.easeOut(duration: 0.12)) { hovering = over } }
    }
}

/// A bookmark: a strip of red cut at the bottom.
struct Ribbon: View {
    var body: some View {
        GeometryReader { geo in
            let w = geo.size.width, h = geo.size.height
            Path { p in
                p.addLines([.zero, CGPoint(x: w, y: 0), CGPoint(x: w, y: h), CGPoint(x: w / 2, y: h - w * 0.4), CGPoint(x: 0, y: h)])
                p.closeSubpath()
            }.fill(Theme.red)
        }
        .accessibilityLabel("Bookmarked")
    }
}

struct CoverView: View {
    let book: Book
    @ObservedObject var library: LibraryStore
    @State private var image: NSImage?

    var body: some View {
        let page = library.state(book).coverPage ?? 0
        let shown = image ?? CoverStore.shared.cached(book, page: page)
        // A scanned jacket is one wide image: show its front, on the side opposite the spine.
        let wide = shown.map { $0.size.width > $0.size.height } ?? false
        Theme.background
            .overlay(alignment: !wide ? .top : library.info(book).leftToRight ? .trailing : .leading) {
                if let shown {
                    Image(nsImage: shown).resizable().interpolation(.high).scaledToFill()
                } else {
                    EmptyPanels().opacity(0.25)
                }
            }
            .clipped()
            .task(id: "\(book.id)#\(page)") { image = await CoverStore.shared.load(book, page: page) }
    }
}
