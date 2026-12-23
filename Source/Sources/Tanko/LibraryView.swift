import SwiftUI
import TankoCore

enum Grouping: String, CaseIterable { case series = "Series", artists = "Artists", folders = "Folders" }
enum Sorting: String, CaseIterable { case title = "Title", artist = "Artist", recent = "Recently Read", added = "Recently Added", size = "Number of Volumes" }
enum Filter: String, CaseIterable { case all = "Everything", unread = "Unread", reading = "Reading", finished = "Finished", favourites = "Favourites" }

enum Metrics {
    static let margin: CGFloat = 32, gap: CGFloat = 26, tile: CGFloat = 146
    static let grid = [GridItem(.adaptive(minimum: 138, maximum: 170), spacing: gap, alignment: .top)]
}

struct LibraryView: View {
    @ObservedObject var library: LibraryStore
    @ObservedObject var state: AppState
    @ObservedObject var window: MainWindow
    @AppStorage("grouping") private var grouping = Grouping.series
    @AppStorage("sorting") private var sorting = Sorting.title
    @AppStorage("filter") private var filter = Filter.all
    @AppStorage("language") private var language = ""
    @FocusState private var searching: Bool

    var body: some View {
        VStack(spacing: 0) {
            header
            ForEach(library.problems.keys.sorted(), id: \.self) { FolderProblem(path: $0, problem: library.problems[$0]!, library: library) }
            if library.books.isEmpty {
                empty
            } else {
                // The overview stays alive underneath, so coming back finds it where it was.
                ZStack {
                    ScrollView { overview.padding(Metrics.margin) }
                        .opacity(state.path.isEmpty ? 1 : 0).disabled(!state.path.isEmpty).accessibilityHidden(!state.path.isEmpty)
                    if let route = state.path.last {
                        ScrollView { page(route).padding(Metrics.margin).frame(maxWidth: .infinity, alignment: .leading) }
                            .background(Theme.background).id(route)
                    }
                }
            }
        }
        .background(Theme.background)
        .tint(Theme.red)
        .dropDestination(for: URL.self) { urls, _ in
            AppDelegate.shared.open(urls: urls)
            return true
        }
        .sheet(item: $state.sheet) { SheetView(sheet: $0, library: library, state: state) }
        .onChange(of: state.searchRequests) { searching = true }
    }

    // MARK: Header

    private var header: some View {
        HStack(spacing: 16) {
            Button { state.path = []; state.search = "" } label: { Wordmark() }.buttonStyle(.plain).help("Back to the whole library")
            if library.scanning { ProgressView().controlSize(.small) }
            Spacer()
            if !library.books.isEmpty { searchField }
            Button { AppDelegate.shared.addManga(nil) } label: { Label("Add", systemImage: "plus") }
                .buttonStyle(InkButton())
            Menu {
                Button("Duplicates…") { state.sheet = .duplicates }
                Button("Reading Statistics…") { state.sheet = .statistics }
                Divider()
                Button("Refresh") { library.rescan() }
                if !library.folders.isEmpty {
                    Menu("Remove Folder") {
                        ForEach(library.folders, id: \.self) { path in
                            Button((path as NSString).abbreviatingWithTildeInPath) { library.removeFolder(path) }
                        }
                    }
                }
                Divider()
                Button("Settings…") { state.sheet = .settings }
            } label: { Image(systemName: "ellipsis") }
                .menuStyle(.borderlessButton).menuIndicator(.hidden).tint(Theme.line).frame(width: 24)
                .help("Library options").accessibilityLabel("Library options")
            if window.isImmersive {
                Button { window.toggleImmersive() } label: { Label("Exit Full Screen", systemImage: "arrow.down.right.and.arrow.up.left") }
                    .buttonStyle(InkButton(outlined: true)).help("Exit full screen (Esc)")
            }
        }
        .padding(.horizontal, Metrics.margin).padding(.top, window.isImmersive ? window.barInset + 10 : 2).padding(.bottom, 10)
    }

    private var searchField: some View {
        HStack(spacing: 7) {
            Image(systemName: "magnifyingglass").foregroundStyle(Theme.secondary)
            TextField("Series, artist, volume", text: $state.search).textFieldStyle(.plain).focused($searching)
                .onChange(of: state.search) { if !state.search.isEmpty { state.path = [] } }
                .onExitCommand { state.search = ""; searching = false }
                .accessibilityLabel("Search")
            if !state.search.isEmpty {
                Button { state.search = "" } label: { Image(systemName: "xmark") }
                    .buttonStyle(.plain).font(.system(size: 10, weight: .bold)).foregroundStyle(Theme.secondary).accessibilityLabel("Clear search")
            }
        }
        .font(.system(size: 13))
        .padding(.vertical, 6)
        .overlay(alignment: .bottom) { (searching ? Theme.red : Theme.line).frame(height: 1.5) }
        .frame(width: 230)
    }

    /// The icon itself, drawn large: three empty panels waiting for a story.
    private var empty: some View {
        ZStack {
            if library.scannedOnce && !library.scanning && library.problems.isEmpty {
                VStack(spacing: 22) {
                    EmptyPanels().frame(width: 250, height: 190)
                    Text("Drop your manga here").font(.system(size: 24, weight: .heavy))
                    Text("Folders of images, CBZ, CBR, CB7, ZIP, RAR, 7Z, PDF or EPUB.\nYour files stay where they are.")
                        .multilineTextAlignment(.center).foregroundStyle(Theme.secondary)
                    Button("Choose Folder or Files…") { AppDelegate.shared.addManga(nil) }.buttonStyle(InkButton())
                }
                .foregroundStyle(Theme.line)
            }
        }
        .frame(maxWidth: .infinity, maxHeight: .infinity)
    }

    // MARK: Overview

    @ViewBuilder private var overview: some View {
        if state.search.trimmingCharacters(in: .whitespaces).isEmpty {
            VStack(alignment: .leading, spacing: 36) {
                let current = library.continueReading
                if let first = current.first {
                    ContinuePanel(book: first, library: library)
                    if current.count > 1 {
                        VStack(alignment: .leading, spacing: 16) {
                            SectionTitle("Also reading")
                            ScrollView(.horizontal, showsIndicators: false) {
                                HStack(alignment: .top, spacing: Metrics.gap) {
                                    ForEach(current.dropFirst().prefix(12)) {
                                        BookTile(book: $0, library: library, full: true, inProgress: true).frame(width: 138)
                                    }
                                }
                                .padding(.top, 8).padding(.trailing, 8)
                            }
                        }
                    }
                }
                if let s = library.catalog.suggestions.first, let a = library.work(s.a), let b = library.work(s.b) {
                    SuggestionPanel(a: a, b: b, reason: s.reason, more: library.catalog.suggestions.count - 1, library: library)
                }
                VStack(alignment: .leading, spacing: 20) {
                    toolbar
                    let works = visible(library.catalog.works)
                    if works.isEmpty {
                        Text("Nothing here with these filters.").foregroundStyle(Theme.secondary)
                    } else {
                        switch grouping {
                        case .series: grid(works.map { Slice(work: $0) })
                        case .artists: SectionsView(sections: byArtist(works), library: library)
                        case .folders: SectionsView(sections: byFolder([], works), library: library)
                        }
                    }
                }
            }
            .frame(maxWidth: .infinity, alignment: .leading)
        } else {
            results
        }
    }

    private var toolbar: some View {
        HStack(spacing: 4) {
            ForEach(Grouping.allCases, id: \.self) { g in
                Tab(title: g.rawValue, active: grouping == g) { grouping = g }
            }
            Spacer()
            Menu {
                Picker("Show", selection: $filter) { ForEach(Filter.allCases, id: \.self) { Text($0.rawValue) } }.pickerStyle(.inline)
                let languages = Array(Set(library.catalog.works.flatMap(\.editions).compactMap(\.language))).sorted()
                if languages.count > 1 {
                    Picker("Language", selection: $language) {
                        Text("Any Language").tag("")
                        ForEach(languages, id: \.self) { Text(languageName($0)).tag($0) }
                    }.pickerStyle(.inline)
                }
            } label: {
                Text([filter == .all ? nil : filter.rawValue, language.isEmpty ? nil : languageName(language)].compactMap { $0 }
                    .joined(separator: ", ").ifEmpty("Filter"))
            }
            .fixedSize().padding(.trailing, 14).help("Choose what to show")
            Menu {
                Picker("Sort by", selection: $sorting) { ForEach(Sorting.allCases, id: \.self) { Text($0.rawValue) } }.pickerStyle(.inline)
            } label: { Text(sorting.rawValue) }
                .fixedSize().help("Sort order")
        }
        .menuStyle(.borderlessButton).tint(Theme.line)
        .font(.system(size: 13))
        .overlay(alignment: .bottom) { Theme.line.opacity(0.18).frame(height: 1).offset(y: 3) }
    }

    private func grid(_ slices: [Slice]) -> some View {
        LazyVGrid(columns: Metrics.grid, alignment: .leading, spacing: 30) {
            ForEach(slices) { WorkTile(work: $0.work, only: $0.books, library: library) }
        }
        .padding(.top, 8)
    }

    // MARK: Filtering, sorting, grouping

    private func visible(_ works: [Work]) -> [Work] {
        // A filter for a language no longer in the library must not hide everything.
        let wanted = works.contains { $0.editions.contains { $0.language == language } } ? language : ""
        let kept = works.filter { work in
            guard wanted.isEmpty || work.editions.contains(where: { $0.language == wanted }) else { return false }
            switch filter {
            case .all: return true
            case .unread: return library.status(work) == .unread
            case .reading: return library.status(work) == .reading
            case .finished: return library.status(work) == .finished
            case .favourites: return library.isFavourite(work)
            }
        }
        // `works` is already in title order and these sorts keep ties that way.
        func sorted<T: Comparable>(_ key: (Work) -> T) -> [Work] {
            kept.enumerated().map { ($0.offset, $0.element, key($0.element)) }.sorted { ($0.2, $0.0) < ($1.2, $1.0) }.map(\.1)
        }
        switch sorting {
        case .title: return kept
        case .artist: return sorted { $0.artists.first?.lowercased() ?? "\u{FFFF}" }
        case .recent: return sorted { -(library.lastRead($0) ?? .distantPast).timeIntervalSince1970 }
        case .added: return sorted { -(library.added($0).timeIntervalSince1970 / 60).rounded() }
        case .size: return sorted { -($0.editions.map(library.volumeCount).max() ?? 0) }
        }
    }

    private func byArtist(_ works: [Work]) -> [LibrarySection] {
        var order: [String: [Work]] = [:]
        for work in works { for artist in work.artists.isEmpty ? [""] : work.artists { order[artist, default: []].append(work) } }
        return order.map { name, works in
            LibrarySection(id: name, title: name.isEmpty ? "Unknown artist" : name, note: library.catalog.artists[name] ?? "",
                           route: name.isEmpty ? nil : .artist(name), slices: works.map { Slice(work: $0) })
        }
        .sorted { a, b in a.id.isEmpty != b.id.isEmpty ? b.id.isEmpty : Formats.naturalOrder(a.title, b.title) }
    }

    /// Sections for the folders directly inside `base` (root folder first, then folder names).
    private func byFolder(_ base: [String], _ works: [Work]) -> [LibrarySection] {
        var found: [[String]: [Slice]] = [:]
        for work in works {
            var mine: [[String]: [Book]] = [:]
            for book in work.books {
                let place = [book.root] + book.folders
                guard place.starts(with: base) else { continue }
                // At the top, a single library folder is skipped: its subfolders are what matters.
                let depth = base.isEmpty ? 2 : base.count + 1
                mine[Array(place.prefix(depth)), default: []].append(book)
            }
            for (folder, books) in mine { found[folder, default: []].append(Slice(work: work, books: books)) }
        }
        let severalRoots = library.folders.count > 1
        return found.map { place, slices in
            let own = place.count == max(base.count, 1)   // books lying directly in the folder itself
            let name = place.count > 1 ? place.last! : (place[0] as NSString).lastPathComponent
            let deeper = !own && slices.contains { s in s.books!.contains { [$0.root].count + $0.folders.count > place.count } }
            return LibrarySection(id: place.joined(separator: "/"), title: own && !base.isEmpty ? "In this folder" : name,
                                  note: severalRoots && place.count == 2 ? (place[0] as NSString).lastPathComponent : "",
                                  route: deeper && slices.count > 1 ? .folder(place) : nil, slices: slices)
        }
        .sorted { Formats.naturalOrder($0.id, $1.id) }
    }

    /// Skips through folders that contain nothing but one other folder.
    private func insideFolder(_ place: [String], _ works: [Work]) -> [LibrarySection] {
        let sections = byFolder(place, works)
        if sections.count == 1, case .folder(let inner) = sections[0].route, inner.count > place.count { return insideFolder(inner, works) }
        return sections
    }

    // MARK: Search

    private struct Found { var artists: [String] = [], works: [Work] = [], books: [Book] = []; var isEmpty: Bool { artists.isEmpty && works.isEmpty && books.isEmpty } }

    private func find(_ query: String, typos: Bool) -> Found {
        let all = library.catalog.works, words = query.split(separator: " ").map(String.init)
        var found = Found()
        found.artists = Set(all.flatMap(\.artists)).filter { Names.matches(query: query, in: [$0, library.catalog.artists[$0] ?? ""], typos: typos) }.sorted()
        found.works = all.filter { Names.matches(query: query, in: $0.searchText, typos: typos) }
        // "berserk 12"
        let number = words.count > 1 ? words.last.flatMap(Double.init) : nil, rest = words.dropLast().joined(separator: " ")
        for work in all where work.books.count > 1 {
            let named = number != nil && Names.matches(query: rest, in: work.searchText, typos: typos)
            found.books += work.books.filter { book in
                let info = library.info(book)
                if named, info.volume == number { return true }
                // A volume's own title: "Le Grand Incendie".
                return query.count >= 3 && !info.subtitle.isEmpty && Names.matches(query: query, in: [info.subtitle], typos: false)
            }
        }
        return found
    }

    @ViewBuilder private var results: some View {
        let query = state.search.trimmingCharacters(in: .whitespaces)
        let exact = find(query, typos: false), found = exact.isEmpty ? find(query, typos: true) : exact
        let artists = found.artists, works = found.works, books = found.books
        VStack(alignment: .leading, spacing: 34) {
            if !artists.isEmpty {
                VStack(alignment: .leading, spacing: 16) {
                    SectionTitle("Artists")
                    FlowLayout(spacing: 10) {
                        ForEach(artists, id: \.self) { name in
                            Button { state.show(.artist(name)) } label: {
                                Text([name, library.catalog.artists[name]].compactMap { $0 }.joined(separator: "  "))
                            }.buttonStyle(InkButton(outlined: true))
                        }
                    }
                }
            }
            if !works.isEmpty {
                VStack(alignment: .leading, spacing: 16) { SectionTitle("Series"); grid(works.map { Slice(work: $0) }) }
            }
            if !books.isEmpty {
                VStack(alignment: .leading, spacing: 16) {
                    SectionTitle("Volumes")
                    LazyVGrid(columns: Metrics.grid, alignment: .leading, spacing: 30) {
                        ForEach(books.prefix(60)) { BookTile(book: $0, library: library, full: true) }
                    }.padding(.top, 8)
                }
            }
            if artists.isEmpty && works.isEmpty && books.isEmpty {
                Text("No matches for “\(query)”").foregroundStyle(Theme.secondary)
            }
        }
        .frame(maxWidth: .infinity, alignment: .leading)
    }

    // MARK: Pages

    @ViewBuilder private func page(_ route: Route) -> some View {
        switch route {
        case .work(let id):
            if let work = library.work(id) { WorkPage(work: work, library: library, state: state) } else { gone }
        case .artist(let name):
            let works = library.catalog.works.filter { $0.artists.contains(name) }
            VStack(alignment: .leading, spacing: 26) {
                PageHeader(title: name, state: state, notes: [library.catalog.artists[name], count(works)])
                grid(works.map { Slice(work: $0) })
            }
        case .folder(let place):
            let works = visible(library.catalog.works.filter { w in w.books.contains { ([$0.root] + $0.folders).starts(with: place) } })
            VStack(alignment: .leading, spacing: 26) {
                PageHeader(title: place.last!, state: state, notes: [place.dropFirst().dropLast().joined(separator: " / ").ifEmpty(nil), count(works)])
                SectionsView(sections: insideFolder(place, works), library: library)
            }
        }
    }

    private var gone: some View { PageHeader(title: "No longer in the library", state: state, notes: []) }

    private func count(_ works: [Work]) -> String {
        let volumes = works.reduce(0) { $0 + $1.books.count }
        return "\(works.count) series · \(volumes) volume\(volumes == 1 ? "" : "s")"
    }
}

func languageName(_ code: String) -> String { Locale(identifier: "en").localizedString(forLanguageCode: code) ?? code }

extension String {
    func ifEmpty(_ other: String) -> String { isEmpty ? other : self }
    func ifEmpty(_ other: String?) -> String? { isEmpty ? other : self }
}

/// A work, or the part of it that lives in one folder.
struct Slice: Identifiable {
    let work: Work
    var books: [Book]?
    var id: String { work.id }
}

struct LibrarySection: Identifiable {
    let id: String, title: String, note: String
    let route: Route?
    let slices: [Slice]
}

/// Titled groups. Small ones share a row, like panels on a page, instead of leaving most of it empty.
struct SectionsView: View {
    let sections: [LibrarySection]
    @ObservedObject var library: LibraryStore
    @State private var width: CGFloat = 900
    /// Clearly wider than the gap between covers, so each folder or artist reads as its own block.
    private static let between: CGFloat = 72

    private struct Row: Identifiable { let id: Int; let sections: [LibrarySection] }

    var body: some View {
        let columns = max(1, Int((width + Metrics.gap) / (Metrics.tile + Metrics.gap)))
        LazyVStack(alignment: .leading, spacing: 56) {
            ForEach(rows(columns)) { row in
                HStack(alignment: .top, spacing: Self.between) {
                    ForEach(row.sections) { section(for: $0, columns) }
                }
            }
        }
        .frame(maxWidth: .infinity, alignment: .leading)
        .background { GeometryReader { geo in Color.clear.onAppear { width = geo.size.width }.onChange(of: geo.size.width) { width = $1 } } }
    }

    private func rows(_ columns: Int) -> [Row] {
        var rows: [[LibrarySection]] = [], room: CGFloat = 0
        for s in sections {
            let need = span(min(s.slices.count, columns))
            if !rows.isEmpty, Self.between + need <= room { rows[rows.count - 1].append(s); room -= Self.between + need }
            else { rows.append([s]); room = width - need }
        }
        return rows.enumerated().map { Row(id: $0.offset, sections: $0.element) }
    }

    private func span(_ tiles: Int) -> CGFloat { CGFloat(tiles) * (Metrics.tile + Metrics.gap) - Metrics.gap }

    private func section(for s: LibrarySection, _ columns: Int) -> some View {
        let across = min(s.slices.count, columns)
        return VStack(alignment: .leading, spacing: 16) {
            SectionTitle(s.title, note: across > 1 ? s.note : "", action: s.route.map { route in { AppDelegate.shared.state.show(route) } })
            LazyVGrid(columns: Array(repeating: GridItem(.fixed(Metrics.tile), spacing: Metrics.gap, alignment: .top), count: across), alignment: .leading, spacing: 30) {
                ForEach(s.slices) { WorkTile(work: $0.work, only: $0.books, library: library) }
            }
            .padding(.top, 8)
        }
        .frame(width: span(across), alignment: .leading)
    }
}

/// Underlined like a caption, with the gutter's slant.
struct Tab: View {
    let title: String, active: Bool
    let action: () -> Void
    @State private var hovering = false

    var body: some View {
        Button(action: action) {
            Text(title).font(.system(size: 14, weight: active ? .bold : .medium))
                .foregroundStyle(active ? Theme.line : hovering ? Theme.red : Theme.secondary)
                .padding(.trailing, 18).padding(.vertical, 6)
                .overlay(alignment: .bottomLeading) { if active { Theme.red.frame(height: 3).padding(.trailing, 18).offset(y: 4) } }
                .contentShape(.rect)
        }
        .buttonStyle(.plain).onHover { hovering = $0 }
        .accessibilityAddTraits(active ? .isSelected : [])
    }
}

struct PageHeader<Extra: View>: View {
    let title: String
    @ObservedObject var state: AppState
    let notes: [String?]
    @ViewBuilder var extra: Extra

    var body: some View {
        VStack(alignment: .leading, spacing: 6) {
            Button { state.back() } label: { Label(backTitle, systemImage: "arrow.left") }
                .buttonStyle(.plain).font(.system(size: 13, weight: .semibold)).foregroundStyle(Theme.secondary)
                .keyboardShortcut(state.sheet == nil && state.reader == nil ? .cancelAction : nil)
            Text(title).font(.system(size: 34, weight: .heavy)).foregroundStyle(Theme.line).textSelection(.enabled)
            extra
            let line = notes.compactMap { $0 }.joined(separator: " · ")
            if !line.isEmpty { Text(line).foregroundStyle(Theme.secondary) }
        }
    }

    private var backTitle: String {
        switch state.path.dropLast().last {
        case .artist(let name): return name
        case .folder(let place): return place.last!
        case .work, nil: return state.search.isEmpty ? "Library" : "Search results"
        }
    }
}

extension PageHeader where Extra == EmptyView {
    init(title: String, state: AppState, notes: [String?]) { self.init(title: title, state: state, notes: notes) { EmptyView() } }
}

/// Two series that may be the same one: the reader decides, once.
struct SuggestionPanel: View {
    let a: Work, b: Work, reason: String, more: Int
    @ObservedObject var library: LibraryStore

    var body: some View {
        HStack(spacing: 18) {
            CoverView(book: a.books[0], library: library).frame(width: 52, height: 75).border(Theme.line, width: 1.5)
            CoverView(book: b.books[0], library: library).frame(width: 52, height: 75).border(Theme.line, width: 1.5)
            VStack(alignment: .leading, spacing: 4) {
                Text("Same series?").font(.system(size: 14, weight: .bold))
                Text("“\(a.title)” and “\(b.title)”").lineLimit(2)
                Text(reason + (more > 0 ? " · \(more) more to check" : "")).foregroundStyle(Theme.secondary).font(.system(size: 11))
            }
            .font(.system(size: 13)).foregroundStyle(Theme.line)
            Spacer()
            Button("Keep Separate") { library.keepApart(a, b) }.buttonStyle(InkButton(outlined: true))
            Button("Combine") { library.combine(a, b) }.buttonStyle(InkButton())
        }
        .padding(18)
        .overlay { Rectangle().strokeBorder(Theme.line, lineWidth: 1.5) }
    }
}

/// A library folder that can't be read, with the way out.
struct FolderProblem: View {
    let path: String, problem: LibraryStore.Problem
    @ObservedObject var library: LibraryStore

    var body: some View {
        let name = (path as NSString).abbreviatingWithTildeInPath
        HStack(spacing: 14) {
            Slanted().fill(Theme.red).frame(width: 9, height: 15)
            VStack(alignment: .leading, spacing: 2) {
                Text(problem == .missing ? "Can’t find \(name)" : "macOS won’t let Tankō read \(name)").font(.system(size: 13, weight: .semibold))
                Text(problem == .missing ? "If you moved it, show Tankō where it is now; your progress will follow. If it’s on an external drive, connect it."
                    : "Allow Tankō in System Settings › Privacy & Security › Files and Folders, or choose the folder again.")
                    .font(.system(size: 11)).foregroundStyle(Theme.secondary)
            }
            Spacer()
            if problem == .forbidden {
                Button("Try Again") { library.rescan() }.buttonStyle(InkButton(outlined: true))
            } else {
                Button("Remove") { library.removeFolder(path) }.buttonStyle(InkButton(outlined: true))
            }
            Button("Locate…") { AppDelegate.shared.locate(path) }.buttonStyle(InkButton())
        }
        .foregroundStyle(Theme.line)
        .padding(.horizontal, Metrics.margin).padding(.vertical, 12)
        .overlay(alignment: .bottom) { Theme.line.opacity(0.18).frame(height: 1) }
    }
}

/// Lays views out in lines, wrapping like text.
struct FlowLayout: Layout {
    var spacing: CGFloat = 8

    private func arrange(_ width: CGFloat, _ subviews: Subviews) -> (CGSize, [CGPoint]) {
        var points: [CGPoint] = [], x: CGFloat = 0, y: CGFloat = 0, line: CGFloat = 0, widest: CGFloat = 0
        for view in subviews {
            let size = view.sizeThatFits(.unspecified)
            if x > 0, x + size.width > width { x = 0; y += line + spacing; line = 0 }
            points.append(CGPoint(x: x, y: y))
            x += size.width + spacing
            line = max(line, size.height)
            widest = max(widest, x - spacing)
        }
        return (CGSize(width: widest, height: y + line), points)
    }

    func sizeThatFits(proposal: ProposedViewSize, subviews: Subviews, cache: inout ()) -> CGSize {
        arrange(proposal.width ?? .infinity, subviews).0
    }

    func placeSubviews(in bounds: CGRect, proposal: ProposedViewSize, subviews: Subviews, cache: inout ()) {
        for (view, p) in zip(subviews, arrange(bounds.width, subviews).1) {
            view.place(at: CGPoint(x: bounds.minX + p.x, y: bounds.minY + p.y), proposal: .unspecified)
        }
    }
}
