import SwiftUI
import TankoCore

enum Sheet: Identifiable, Equatable {
    case edit(String), combine(String), duplicates, statistics, settings
    var id: String { "\(self)" }
}

struct SheetView: View {
    let sheet: Sheet
    @ObservedObject var library: LibraryStore
    @ObservedObject var state: AppState

    var body: some View {
        Group {
            switch sheet {
            case .edit(let id): if let work = library.work(id) { EditSheet(work: work, library: library, close: close) }
            case .combine(let id): if let work = library.work(id) { CombineSheet(work: work, library: library, close: close) }
            case .duplicates: DuplicatesSheet(library: library, close: close)
            case .statistics: StatisticsSheet(library: library, close: close)
            case .settings: SettingsSheet(library: library, close: close)
            }
        }
        .padding(28)
        .foregroundStyle(Theme.line)
        .background(Theme.background)
        .tint(Theme.red)
    }

    private func close() { state.sheet = nil }
}

private struct SheetTitle: View {
    let title: String
    init(_ title: String) { self.title = title }
    var body: some View { Text(title).font(.system(size: 22, weight: .heavy)).accessibilityAddTraits(.isHeader) }
}

private struct Field: View {
    let label: String
    @Binding var text: String
    var hint = ""
    var body: some View {
        VStack(alignment: .leading, spacing: 5) {
            Text(label).font(.system(size: 12, weight: .semibold)).foregroundStyle(Theme.secondary)
            TextField(hint, text: $text).textFieldStyle(.plain).font(.system(size: 15)).padding(.vertical, 5)
                .overlay(alignment: .bottom) { Theme.line.frame(height: 1.5) }.accessibilityLabel(label)
        }
    }
}

struct EditSheet: View {
    let work: Work
    let library: LibraryStore
    let close: () -> Void
    @State private var title: String
    @State private var artists: String
    @State private var languages: [String: String]

    init(work: Work, library: LibraryStore, close: @escaping () -> Void) {
        (self.work, self.library, self.close) = (work, library, close)
        _title = State(initialValue: work.title)
        _artists = State(initialValue: work.artists.joined(separator: ", "))
        var languages: [String: String] = [:]
        for group in work.groups {
            languages[group] = library.corrections.edits[group]?.language ?? group.components(separatedBy: "|").dropFirst().first ?? ""
        }
        _languages = State(initialValue: languages)
    }

    var body: some View {
        VStack(alignment: .leading, spacing: 20) {
            SheetTitle("Edit info")
            Field(label: "Title", text: $title)
            if !work.otherTitles.isEmpty {
                FlowLayout(spacing: 8) {
                    ForEach([work.title] + work.otherTitles.prefix(8), id: \.self) { name in LinkText(text: name) { title = name } }
                }
            }
            Field(label: "Artists", text: $artists, hint: "Separate several names with commas")
            ForEach(work.groups, id: \.self) { group in
                HStack {
                    Text(library.groupName(group, in: work)).font(.system(size: 13)).lineLimit(1)
                    Spacer()
                    Picker("Language", selection: Binding(get: { languages[group] ?? "" }, set: { languages[group] = $0 })) {
                        Text("Unknown").tag("")
                        ForEach(["ja", "fr", "en", "es", "it", "de", "pt", "ko", "zh"], id: \.self) { Text(languageName($0)).tag($0) }
                    }
                    .labelsHidden().frame(width: 130)
                }
            }
            Text("This changes how Tankō shows the series. Your files are not renamed.").font(.system(size: 11)).foregroundStyle(Theme.secondary)
            HStack(spacing: 10) {
                if library.isEdited(work) { Button("Reset") { library.resetEdits(work); close() }.buttonStyle(InkButton(outlined: true)) }
                Spacer()
                Button("Cancel", action: close).buttonStyle(InkButton(outlined: true)).keyboardShortcut(.cancelAction)
                Button("Save", action: save).buttonStyle(InkButton()).keyboardShortcut(.defaultAction)
                    .disabled(title.trimmingCharacters(in: .whitespaces).isEmpty)
            }
        }
        .frame(width: 440)
    }

    private func save() {
        let names = artists.split(separator: ",").map { $0.trimmingCharacters(in: .whitespaces) }.filter { !$0.isEmpty }
        let changed = languages.filter { group, language in language != (library.corrections.edits[group]?.language ?? group.components(separatedBy: "|").dropFirst().first ?? "") }
        library.edit(work, title: title.trimmingCharacters(in: .whitespaces), artists: names, languages: changed)
        close()
    }
}

struct CombineSheet: View {
    let work: Work
    @ObservedObject var library: LibraryStore
    let close: () -> Void
    @State private var search = ""

    var body: some View {
        VStack(alignment: .leading, spacing: 18) {
            SheetTitle("Combine “\(work.title)” with…")
            Field(label: "Search", text: $search)
            ScrollView {
                LazyVStack(alignment: .leading, spacing: 0) {
                    ForEach(library.catalog.works.filter { $0.id != work.id && Names.matches(query: search, in: $0.searchText) }) { other in
                        Button { library.combine(work, other); close() } label: {
                            HStack(spacing: 14) {
                                CoverView(book: other.books[0], library: library).frame(width: 34, height: 49).border(Theme.line, width: 1)
                                VStack(alignment: .leading, spacing: 2) {
                                    Text(other.title).font(.system(size: 13, weight: .semibold))
                                    Text(other.artists.joined(separator: ", ")).font(.system(size: 11)).foregroundStyle(Theme.secondary)
                                }
                                Spacer()
                            }
                            .padding(.vertical, 7).contentShape(.rect)
                        }
                        .buttonStyle(.plain)
                    }
                }
            }
            .frame(height: 320)
            HStack { Spacer(); Button("Cancel", action: close).buttonStyle(InkButton(outlined: true)).keyboardShortcut(.cancelAction) }
        }
        .frame(width: 440)
    }
}

struct DuplicatesSheet: View {
    @ObservedObject var library: LibraryStore
    let close: () -> Void
    @State private var doomed: Book?
    @State private var failure: String?

    var body: some View {
        let found = library.duplicates
        VStack(alignment: .leading, spacing: 18) {
            SheetTitle("Duplicates")
            if found.isEmpty {
                Text("Every volume is there only once.").foregroundStyle(Theme.secondary).frame(height: 80, alignment: .top)
            } else {
                Text("The same volume in the same language, stored more than once.").foregroundStyle(Theme.secondary)
                ScrollView {
                    VStack(alignment: .leading, spacing: 24) {
                        ForEach(found, id: \.books[0].id) { group in
                            VStack(alignment: .leading, spacing: 10) {
                                SectionTitle(group.work.title, note: group.label)
                                ForEach(group.books) { copy($0) }
                            }
                        }
                    }
                }
                .frame(height: 400)
            }
            HStack { Spacer(); Button("Done", action: close).buttonStyle(InkButton()).keyboardShortcut(.cancelAction) }
        }
        .frame(width: 620)
        .alert("Move this copy to the Trash?", isPresented: Binding(get: { doomed != nil }, set: { if !$0 { doomed = nil } }), presenting: doomed) { book in
            Button("Move to Trash", role: .destructive) {
                do { try library.moveToTrash(book) } catch { failure = error.localizedDescription }
            }
            Button("Cancel", role: .cancel) {}
        } message: { Text($0.url.lastPathComponent + "\n\nYou can put it back from the Trash.") }
        .alert("Couldn’t move the file", isPresented: Binding(get: { failure != nil }, set: { if !$0 { failure = nil } })) {
            Button("OK") {}
        } message: { Text(failure ?? "") }
    }

    private func copy(_ book: Book) -> some View {
        let pages = library.info(book).pages ?? 0, bytes = ProbeStore.shared.bytes(book), state = library.state(book)
        return HStack(spacing: 14) {
            CoverView(book: book, library: library).frame(width: 44, height: 64).border(Theme.line, width: 1)
            VStack(alignment: .leading, spacing: 3) {
                Text(book.url.lastPathComponent).font(.system(size: 12, weight: .semibold)).lineLimit(2)
                Text((book.url.deletingLastPathComponent().path as NSString).abbreviatingWithTildeInPath).lineLimit(1).truncationMode(.middle)
                Text(["\(pages) pages", bytes.formatted(.byteCount(style: .file)), state.finished ? "read" : state.started ? "on page \(state.page + 1)" : nil]
                    .compactMap { $0 }.joined(separator: " · "))
            }
            .font(.system(size: 11)).foregroundStyle(Theme.line.opacity(0.8))
            Spacer()
            Button("Show") { NSWorkspace.shared.activateFileViewerSelecting([book.url]) }.buttonStyle(InkButton(outlined: true))
            Button("Trash…") { doomed = book }.buttonStyle(InkButton(outlined: true))
        }
    }
}

struct StatisticsSheet: View {
    @ObservedObject var library: LibraryStore
    let close: () -> Void

    var body: some View {
        let days = (0..<30).reversed().map { library.log(daysAgo: $0) }
        let most = max(days.map(\.log.pages).max() ?? 0, 1), total = library.totalLog
        VStack(alignment: .leading, spacing: 24) {
            SheetTitle("Reading")
            HStack(alignment: .top, spacing: 36) {
                figure(library.finishedCount.formatted(), "volumes read")
                figure(total.pages.formatted(), "pages read")
                figure(time(total.seconds), "reading")
                figure("\(streak)", streak == 1 ? "day in a row" : "days in a row")
            }
            VStack(alignment: .leading, spacing: 8) {
                Text("Pages, last 30 days").font(.system(size: 12, weight: .semibold)).foregroundStyle(Theme.secondary)
                HStack(alignment: .bottom, spacing: 5) {
                    ForEach(days, id: \.date) { day in
                        Rectangle().fill(day.log.pages > 0 ? Theme.red : Theme.line.opacity(0.16))
                            .frame(height: max(2, 110 * CGFloat(day.log.pages) / CGFloat(most)))
                            .help("\(day.date.formatted(date: .abbreviated, time: .omitted)): \(day.log.pages) pages")
                            .accessibilityLabel("\(day.date.formatted(date: .abbreviated, time: .omitted)), \(day.log.pages) pages")
                    }
                }
                .frame(height: 110, alignment: .bottom)
                HStack { Text(days.first!.date, format: .dateTime.day().month()); Spacer(); Text("Today") }
                    .font(.system(size: 11)).foregroundStyle(Theme.secondary)
            }
            HStack {
                Text("Counted on this Mac only.").font(.system(size: 11)).foregroundStyle(Theme.secondary)
                Spacer()
                Button("Done", action: close).buttonStyle(InkButton()).keyboardShortcut(.cancelAction)
            }
        }
        .frame(width: 520)
    }

    /// Today counts once you've read; until then yesterday keeps the streak alive.
    private var streak: Int {
        var day = library.log(daysAgo: 0).log.pages > 0 ? 0 : 1, count = 0
        while library.log(daysAgo: day).log.pages > 0 { count += 1; day += 1 }
        return count
    }

    private func figure(_ value: String, _ label: String) -> some View {
        VStack(alignment: .leading, spacing: 2) {
            Text(value).font(.system(size: 28, weight: .heavy).monospacedDigit())
            Text(label).font(.system(size: 12)).foregroundStyle(Theme.secondary)
        }
        .accessibilityElement(children: .combine)
    }

    private func time(_ seconds: Double) -> String {
        let minutes = Int(seconds / 60)
        return minutes < 60 ? "\(minutes) min" : "\(minutes / 60) h \(minutes % 60)"
    }
}

struct SettingsSheet: View {
    @ObservedObject var library: LibraryStore
    let close: () -> Void
    @AppStorage("defaultMode") private var mode = ReaderPrefs.Mode.double
    @AppStorage("openFullScreen") private var fullScreen = false
    @AppStorage(PageTurn.key) private var pageTurn = PageTurn.slide
    @AppStorage("combineWorks") private var combine = true
    @AppStorage("hoverLookup") private var lookup = true
    @AppStorage(Frequency.key) private var frequency = Frequency.bar
    @ObservedObject private var uyomi = Uyomi.shared
    @State private var problem: String?
    @AppStorage("titleLanguage") private var titles = "mine"
    @AppStorage("backdrop") private var backdrop = Backdrop.black

    var body: some View {
        VStack(alignment: .leading, spacing: 22) {
            SheetTitle("Settings")
            section("Reading") {
                row("New series open as") {
                    Picker("New series open as", selection: $mode) {
                        Text("Two pages").tag(ReaderPrefs.Mode.double); Text("Single page").tag(ReaderPrefs.Mode.single)
                    }
                }
                row("Page turns") { Picker("Page turns", selection: $pageTurn) { ForEach(PageTurn.allCases, id: \.self) { Text($0.rawValue) } } }
                row("Background") { Picker("Background", selection: $backdrop) { ForEach(Backdrop.allCases, id: \.self) { Text($0.rawValue) } } }
                row("Open books in full screen") { Toggle("Open books in full screen", isOn: $fullScreen) }
                Text("Manga reads right to left; folders named BD or Comics read left to right, and tall webtoons scroll. Changing any of these while reading is remembered for that series.")
                    .font(.system(size: 11)).foregroundStyle(Theme.secondary).fixedSize(horizontal: false, vertical: true)
            }
            section("Word lookup") {
                if let folder = uyomi.folder {
                    row("Look up words under the pointer") { Toggle("Look up words under the pointer", isOn: $lookup) }
                    row("Word frequency") { Picker("Word frequency", selection: $frequency) { ForEach(Frequency.allCases, id: \.self) { Text($0.rawValue) } } }
                    Text("The bar is full for the most common words and nearly empty for rare ones. The rank is the word’s place among the most used: #1 is the most common.")
                        .font(.system(size: 11)).foregroundStyle(Theme.secondary).fixedSize(horizontal: false, vertical: true)
                    HStack(alignment: .firstTextBaseline) {
                        Text("Uses the dictionaries, settings and Anki deck of Uyomi, in \((folder.path as NSString).abbreviatingWithTildeInPath). For books in Japanese.")
                            .font(.system(size: 11)).foregroundStyle(Theme.secondary).fixedSize(horizontal: false, vertical: true)
                        Spacer()
                        Button("Disconnect") { uyomi.connect(nil) }.buttonStyle(.link).font(.system(size: 12))
                    }
                } else {
                    HStack(alignment: .center, spacing: 16) {
                        Text("Optional. Connect Uyomi, installed from its source code, to see what a Japanese word means by resting the pointer on it.")
                            .font(.system(size: 11)).foregroundStyle(Theme.secondary).fixedSize(horizontal: false, vertical: true)
                        Spacer(minLength: 0)
                        Button("Connect…", action: connect).buttonStyle(InkButton(outlined: true)).fixedSize()
                    }
                    if let problem { Text(problem).font(.system(size: 11)).foregroundStyle(Theme.red).fixedSize(horizontal: false, vertical: true) }
                }
            }
            section("Library") {
                row("Show titles in") { Picker("Show titles in", selection: $titles) { Text("My language").tag("mine"); Text("Original language").tag("original") } }
                row("Combine the same series automatically") { Toggle("Combine the same series automatically", isOn: $combine) }
            }
            HStack(spacing: 10) {
                Button("Show Library Data") { NSWorkspace.shared.activateFileViewerSelecting([LibraryStore.folder]) }
                    .buttonStyle(InkButton(outlined: true)).help("Your progress and daily backups")
                Button("Rebuild Covers") { CoverStore.shared.clear(); library.rescan() }.buttonStyle(InkButton(outlined: true))
                Spacer()
                Button("Done", action: close).buttonStyle(InkButton()).keyboardShortcut(.cancelAction)
            }
        }
        .frame(width: 480)
        .onChange(of: combine) { library.settingsChanged() }
        .onChange(of: titles) { library.settingsChanged() }
    }

    /// The folder is always confirmed by the reader, even when it was found.
    private func connect() {
        let panel = NSOpenPanel()
        panel.message = "Choose the folder of Uyomi’s source code"
        panel.prompt = "Connect"
        (panel.canChooseFiles, panel.canChooseDirectories) = (false, true)
        panel.directoryURL = Uyomi.suggestion()
        guard panel.runModal() == .OK, let folder = panel.url else { return }
        problem = Uyomi.isUyomi(folder) ? nil : "That folder doesn’t hold Uyomi’s source code with its .venv. The ready-made Uyomi app can’t be connected."
        if problem == nil { uyomi.connect(folder) }
    }

    private func section<C: View>(_ title: String, @ViewBuilder _ content: () -> C) -> some View {
        VStack(alignment: .leading, spacing: 10) { SectionTitle(title); content() }
    }

    private func row<C: View>(_ label: String, @ViewBuilder _ control: () -> C) -> some View {
        HStack {
            Text(label).font(.system(size: 13)).accessibilityHidden(true)
            Spacer()
            control().labelsHidden().toggleStyle(.switch).controlSize(.small).fixedSize()
        }
    }
}
