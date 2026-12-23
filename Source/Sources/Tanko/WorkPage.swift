import SwiftUI
import TankoCore

/// One series: its editions, volumes, and what is known about it.
struct WorkPage: View {
    let work: Work
    @ObservedObject var library: LibraryStore
    @ObservedObject var state: AppState
    @State private var chosen: String?

    var body: some View {
        let edition = work.editions.first { $0.id == chosen } ?? library.currentEdition(work)
        VStack(alignment: .leading, spacing: 26) {
            PageHeader(title: work.title, state: state, notes: [summary(edition)]) {
                if !names.isEmpty { Text(names.joined(separator: "  ·  ")).foregroundStyle(Theme.secondary).textSelection(.enabled) }
                if !work.artists.isEmpty {
                    HStack(spacing: 14) {
                        ForEach(work.artists, id: \.self) { name in
                            LinkText(text: [name, library.catalog.artists[name]].compactMap { $0 }.joined(separator: "  ")) { state.show(.artist(name)) }
                        }
                    }
                    .padding(.vertical, 2)
                }
            }
            actions(edition)
            if work.editions.count > 1 {
                HStack(spacing: 4) {
                    ForEach(work.editions) { e in
                        Tab(title: e.name.ifEmpty("Unknown language"), active: e.id == edition.id) { chosen = e.id }
                    }
                }
            }
            if !edition.missing.isEmpty {
                HStack(spacing: 8) {
                    Slanted().stroke(Theme.red, lineWidth: 1.5).frame(width: 9, height: 14)
                    Text("Missing volume\(edition.missing.count == 1 ? "" : "s") \(Numbers.ranges(edition.missing))")
                }
                .font(.system(size: 13)).foregroundStyle(Theme.secondary)
            }
            LazyVGrid(columns: Metrics.grid, alignment: .leading, spacing: 30) {
                ForEach(edition.books) { BookTile(book: $0, library: library) }
            }
            .padding(.top, 4)
            let more = library.catalog.works.filter { w in w.id != work.id && w.artists.contains { work.artists.contains($0) } }
            if !more.isEmpty {
                VStack(alignment: .leading, spacing: 16) {
                    SectionTitle("Also by \(work.artists.prefix(2).joined(separator: " and "))")
                    LazyVGrid(columns: Metrics.grid, alignment: .leading, spacing: 30) {
                        ForEach(more) { WorkTile(work: $0, library: library) }
                    }
                    .padding(.top, 8)
                }
                .padding(.top, 12)
            }
        }
    }

    /// Other titles, without near-repeats such as "Bonne Nuit Punpun!".
    private var names: [String] {
        var seen: Set = [Names.key(work.title)]
        return work.otherTitles.filter { seen.insert(Names.key($0)).inserted }
    }

    private func summary(_ edition: Edition) -> String {
        let read = library.readCount(edition), pages = edition.books.compactMap { library.info($0).pages }.reduce(0, +)
        let count = library.volumeCount(edition)
        return ["\(count) volume\(count == 1 ? "" : "s")", pages > 0 ? "\(pages.formatted()) pages" : nil, read > 0 ? "\(read) read" : nil]
            .compactMap { $0 }.joined(separator: " · ")
    }

    private func actions(_ edition: Edition) -> some View {
        let next = library.nextToRead(edition), started = library.state(next).started
        return HStack(spacing: 10) {
            Button { AppDelegate.shared.open(next) } label: { Text("\(started ? "Continue" : "Read") \(library.label(next).prefixLowercased)") }
                .buttonStyle(InkButton())
            Button { library.toggleFavourite(work) } label: {
                Image(systemName: library.isFavourite(work) ? "star.fill" : "star").foregroundStyle(library.isFavourite(work) ? Theme.red : Theme.line)
                    .frame(width: 26, height: 26).contentShape(.rect)
            }
            .buttonStyle(.plain).help("Favourite").accessibilityLabel(library.isFavourite(work) ? "Remove from favourites" : "Add to favourites")
            Button { state.sheet = .edit(work.id) } label: { Image(systemName: "pencil").frame(width: 26, height: 26).contentShape(.rect) }
                .buttonStyle(.plain).help("Edit title, artists and language").accessibilityLabel("Edit info")
            Menu { WorkMenu(work: work, library: library) } label: { Image(systemName: "ellipsis") }
                .menuStyle(.borderlessButton).menuIndicator(.hidden).tint(Theme.line).frame(width: 26).accessibilityLabel("More")
        }
        .font(.system(size: 14, weight: .medium)).foregroundStyle(Theme.line)
    }
}

extension String {
    /// "Volume 3" -> "volume 3", for use inside a sentence; other names are left alone.
    var prefixLowercased: String { hasPrefix("Volume ") || hasPrefix("Chapter ") ? prefix(1).lowercased() + dropFirst() : self }
}

struct LinkText: View {
    let text: String
    let action: () -> Void
    @State private var hovering = false
    var body: some View {
        Button(action: action) {
            Text(text).font(.system(size: 14, weight: .semibold)).foregroundStyle(hovering ? Theme.red : Theme.line)
                .underline(color: hovering ? Theme.red : Theme.line.opacity(0.35)).contentShape(.rect)
        }
        .buttonStyle(.plain).onHover { hovering = $0 }
    }
}
