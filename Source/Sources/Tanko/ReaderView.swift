import SwiftUI
import TankoCore

enum Backdrop: String, CaseIterable {
    case black = "Black", gray = "Gray", paper = "Paper", white = "White"
    var color: Color {
        switch self {
        case .black: return .black
        case .gray: return Color(white: 0.17)
        case .paper: return Theme.paper
        case .white: return .white
        }
    }
}

struct ReaderView: View {
    @Environment(\.accessibilityReduceMotion) private var still
    @ObservedObject var model: ReaderModel
    @ObservedObject var library: LibraryStore
    @ObservedObject var window: MainWindow
    @AppStorage("backdrop") private var backdrop = Backdrop.black
    @AppStorage("dim") private var dim = 0.0

    var body: some View {
        ZStack {
            backdrop.color.ignoresSafeArea()
            switch model.status {
            case .loading:
                ProgressView("Opening…").padding(24).panel()
            case .failed(let message):
                VStack(spacing: 14) {
                    Image(systemName: "exclamationmark.triangle").font(.largeTitle)
                    Text(model.title).font(.headline)
                    Text(message).multilineTextAlignment(.center)
                    Button("Back to Library") { AppDelegate.shared.closeBook() }.buttonStyle(InkButton())
                }
                .padding(28).frame(maxWidth: 420)
                .panel()
            case .ready:
                CanvasView(model: model)
                    .overlay { WordLayer(words: model.words, model: model) }
                    .padding(.top, window.notchHeight)  // never hide art behind the camera notch
                Color.black.opacity(dim).ignoresSafeArea().allowsHitTesting(false)
                if model.isBookmarked {
                    Ribbon().frame(width: 18, height: 40)
                        .frame(maxWidth: .infinity, maxHeight: .infinity, alignment: .topTrailing)
                        .padding(.trailing, 26).padding(.top, window.notchHeight).allowsHitTesting(false)
                }
                controls
                if model.showEnd { endCard }
                switch model.panel {
                case .help: HelpCard { model.panel = nil }.panel()
                case .pages: PagesPanel(model: model).padding(.top, window.notchHeight)
                case .goTo: GoToCard(model: model).panel()
                case nil: EmptyView()
                }
                if let toast = model.toast {
                    Text(toast).font(.system(size: 14, weight: .semibold)).foregroundStyle(Theme.paper)
                        .padding(.horizontal, 24).padding(.vertical, 10)
                        .background(Theme.ink, in: Slanted()).allowsHitTesting(false)
                }
            }
        }
    }

    private var controls: some View {
        VStack(spacing: 0) {
            topBar.offset(y: model.controlsVisible || still ? 0 : -44)
            Spacer()
            bottomBar.offset(y: model.controlsVisible || still ? 0 : 44)
        }
        .tint(Theme.red)
        .opacity(model.controlsVisible ? 1 : 0)
        .allowsHitTesting(model.controlsVisible)
        // They glide in from their edge, and leave a little more slowly.
        .animation(model.controlsVisible ? .easeOut(duration: 0.24) : .easeInOut(duration: 0.32), value: model.controlsVisible)
    }

    private var topBar: some View {
        HStack(spacing: 6) {
            BarButton("Library", icon: "chevron.left", help: "Back to library (Backspace)") { AppDelegate.shared.closeBook() }
            Text(model.title).font(.system(size: 14, weight: .bold)).lineLimit(1).truncationMode(.middle).padding(.horizontal, 6)
            Spacer(minLength: 12)
            ForEach([
                (ReaderPrefs.Mode.single, "rectangle.portrait", "Single page (D)"),
                (.double, "book", "Two pages (D)"),
                (.strip, "scroll", "Long strip, for webtoons (V)"),
            ], id: \.0) { mode, icon, help in
                BarButton(icon: icon, help: help, active: model.prefs.mode == mode) { model.setMode(mode) }
            }
            Divider().frame(height: 18)
            if !model.isStrip {
                BarButton(model.prefs.rightToLeft ? "Right to left" : "Left to right",
                          icon: model.prefs.rightToLeft ? "arrow.left" : "arrow.right",
                          help: "Reading direction (R)") { model.toggleDirection() }
                BarButton(icon: "arrow.left.and.right.square", help: "Fit width (W)", active: model.prefs.fitWidth) {
                    model.toggleFit()
                }
            }
            if model.prefs.mode == .double {
                BarButton(icon: "rectangle.righthalf.inset.filled.arrow.right",
                          help: "Shift page pairing if spreads look split (S)") { model.shiftPairing() }
            }
            BarButton(icon: "square.grid.3x3", help: "All pages (T)") { model.toggle(.pages) }
            BarButton(icon: model.isBookmarked ? "bookmark.fill" : "bookmark", help: "Bookmark (B)") { model.toggleBookmark() }
            if model.words.offered { WordsButton(model: model, words: model.words) }
            if PageText.supported {
                BarButton(icon: "text.viewfinder", help: "Select text on the page (L)", active: model.liveText) { model.toggleLiveText() }
            }
            Menu {
                if !model.isStrip {
                    Toggle("Crop Margins (C)", isOn: Binding(get: { model.prefs.crop == true }, set: { _ in model.toggleCrop() }))
                    Divider()
                }
                Picker("Background", selection: $backdrop) {
                    ForEach(Backdrop.allCases, id: \.self) { Text($0.rawValue) }
                }.pickerStyle(.inline)
                Picker("Dim Pages", selection: $dim) {
                    Text("Off").tag(0.0); Text("A Little").tag(0.15); Text("Evening").tag(0.3); Text("Night").tag(0.5)
                }.pickerStyle(.inline)
            } label: { Image(systemName: "circle.lefthalf.filled") }
                .menuStyle(.borderlessButton).menuIndicator(.hidden).tint(Theme.paper).frame(width: 30).help("Page appearance").accessibilityLabel("Page appearance")
            BarButton(icon: "keyboard", help: "Shortcuts (H)") { model.toggle(.help) }
            if window.isImmersive {
                BarButton("Exit Full Screen", icon: "arrow.down.right.and.arrow.up.left", help: "Exit full screen (Esc)") { window.toggleImmersive() }
            } else {
                BarButton(icon: "arrow.up.left.and.arrow.down.right", help: "Full screen (F)") { window.toggleImmersive() }
            }
        }
        .padding(.horizontal, 14).padding(.top, 8 + window.barInset).padding(.bottom, 8 + SlopedBar.slope)
        .bar(atTop: true)
    }

    private var bottomBar: some View {
        let rtl = model.prefs.rightToLeft && !model.isStrip
        let previous = library.neighbour(of: model.book, -1), next = library.neighbour(of: model.book, 1)
        let back = BarButton(icon: rtl ? "forward.end" : "backward.end", help: previous.map { "Previous: \(library.label($0)) (P)" } ?? "") {
            model.openNeighbour(-1)
        }.disabled(previous == nil)
        let ahead = BarButton(icon: rtl ? "backward.end" : "forward.end", help: next.map { "Next: \(library.label($0)) (N)" } ?? "") {
            model.openNeighbour(1)
        }.disabled(next == nil)
        return HStack(spacing: 12) {
            if rtl { ahead } else { back }
            PageSlider(page: model.page, count: model.pageCount, rightToLeft: rtl, bookmarks: model.bookmarks, thumbnails: model.thumbnails) { model.go(to: $0) }
            Button { model.toggle(.goTo) } label: { Text(model.pageLabel).font(.callout.monospacedDigit()).frame(minWidth: 84).contentShape(.rect) }
                .buttonStyle(.plain).focusable(false).help("Go to page (G)")
            if rtl { back } else { ahead }
        }
        .frame(maxWidth: 820)
        .padding(.horizontal, 14).padding(.top, 8 + SlopedBar.slope).padding(.bottom, 10)
        .frame(maxWidth: .infinity)
        .bar(atTop: false)
    }

    /// Manga end on 完, "the end". So does this one.
    private var endCard: some View {
        VStack(spacing: 14) {
            Text("完").font(.custom("HiraMinProN-W6", size: 76)).foregroundStyle(Theme.red)
                .accessibilityLabel("The end")
            Text("You finished \(model.title)").font(.system(size: 14, weight: .semibold)).multilineTextAlignment(.center)
            if let next = library.neighbour(of: model.book, 1) {
                CoverView(book: next, library: library).frame(width: 118, height: 171).border(Theme.ink, width: 2).padding(.top, 6)
                Button("Read \(library.label(next).prefixLowercased)") { model.openNeighbour(1) }.buttonStyle(InkButton())
                Text("or turn the page again").font(.caption).foregroundStyle(Theme.secondary)
            }
            Button("Back to Library") { AppDelegate.shared.closeBook() }.buttonStyle(InkButton(outlined: true))
        }
        .padding(28).frame(width: 330)
        .foregroundStyle(Theme.ink)
        .background(Theme.paper)
        .overlay { Rectangle().strokeBorder(Theme.ink, lineWidth: 4) }
        .environment(\.colorScheme, .light)
    }
}

struct BarButton: View {
    let title: String?
    let icon: String
    let help: String
    let active: Bool
    let action: () -> Void

    init(_ title: String? = nil, icon: String, help: String, active: Bool = false, action: @escaping () -> Void) {
        (self.title, self.icon, self.help, self.active, self.action) = (title, icon, help, active, action)
    }

    var body: some View {
        Button(action: action) {
            HStack(spacing: 5) {
                Image(systemName: icon)
                if let title { Text(title) }
            }
            .frame(minWidth: 20, minHeight: 20).padding(.horizontal, 8).padding(.vertical, 4)
            .background(active ? Theme.red : .clear, in: Slanted())
            .contentShape(.rect)
        }
        .buttonStyle(.plain).focusable(false).help(help).accessibilityLabel(title ?? help)
    }
}

/// Scrubber that fills from the right for right-to-left books, matching how pages turn.
struct PageSlider: View {
    let page: Int, count: Int, rightToLeft: Bool
    let bookmarks: [Int]
    let thumbnails: ThumbnailLoader?
    let onChange: (Int) -> Void
    @State private var hovered: Int?

    var body: some View {
        GeometryReader { geo in
            let fraction = count > 1 ? CGFloat(page) / CGFloat(count - 1) : 0
            let place = { (f: CGFloat) in (rightToLeft ? 1 - f : f) * geo.size.width }
            let x = place(fraction)
            let target = { (at: CGFloat) -> Int in
                let f = min(max(at / geo.size.width, 0), 1)
                return Int(((rightToLeft ? 1 - f : f) * CGFloat(count - 1)).rounded())
            }
            ZStack(alignment: rightToLeft ? .trailing : .leading) {
                Rectangle().fill(Theme.paper.opacity(0.28)).frame(height: 3)
                Rectangle().fill(Theme.red).frame(width: fraction * geo.size.width, height: 3)
            }
            .frame(maxHeight: .infinity)
            .overlay {
                ForEach(bookmarks, id: \.self) { mark in
                    Slanted().fill(Theme.red).frame(width: 6, height: 12)
                        .position(x: place(count > 1 ? CGFloat(mark) / CGFloat(count - 1) : 0), y: geo.size.height / 2)
                }
            }
            .overlay { Slanted().fill(Theme.paper).frame(width: 11, height: 20).position(x: x, y: geo.size.height / 2) }
            .contentShape(.rect)
            .gesture(DragGesture(minimumDistance: 0).onChanged { drag in
                hovered = target(drag.location.x)
                if target(drag.location.x) != page { onChange(target(drag.location.x)) }
            })
            .onContinuousHover { phase in
                if case .active(let p) = phase { hovered = target(p.x) } else { hovered = nil }
            }
            .overlay {
                if let hovered, let thumbnails {
                    VStack(spacing: 4) {
                        PageThumbnail(page: hovered, thumbnails: thumbnails).frame(width: 96, height: 136)
                        Text("\(hovered + 1)").font(.caption.monospacedDigit())
                    }
                    .padding(6).background(Theme.ink).overlay { Rectangle().strokeBorder(Theme.paper, lineWidth: 1.5) }
                    .position(x: min(max(place(count > 1 ? CGFloat(hovered) / CGFloat(count - 1) : 0), 54), geo.size.width - 54), y: -112)
                    .allowsHitTesting(false)
                }
            }
        }
        .frame(height: 22)
        .accessibilityElement()
        .accessibilityLabel("Page")
        .accessibilityValue("\(page + 1) of \(count)")
        .accessibilityAdjustableAction { onChange($0 == .increment ? page + 1 : page - 1) }
    }
}

struct PageThumbnail: View {
    let page: Int
    let thumbnails: ThumbnailLoader
    @State private var loaded: (page: Int, image: CGImage)?

    var body: some View {
        ZStack {
            Theme.paper.opacity(0.08)
            if let image = thumbnails.cached(page) ?? (loaded?.page == page ? loaded?.image : nil) {
                Image(decorative: image, scale: 1).resizable().interpolation(.high).scaledToFit()
            }
        }
        .task(id: page) { if let image = await thumbnails.load(page) { loaded = (page, image) } }
    }
}

/// Every page at a glance, in reading order, with bookmarks a click away.
struct PagesPanel: View {
    @ObservedObject var model: ReaderModel
    @State private var onlyBookmarks = false

    var body: some View {
        let pages = onlyBookmarks ? model.bookmarks : Array(0..<model.pageCount)
        VStack(spacing: 0) {
            HStack(spacing: 6) {
                SectionTitle(onlyBookmarks ? "Bookmarks" : "Pages")
                Spacer()
                BarButton("Bookmarks", icon: "bookmark", help: "Show only bookmarked pages", active: onlyBookmarks) { onlyBookmarks.toggle() }
                BarButton(icon: "xmark", help: "Close (Esc)") { model.panel = nil }
            }
            .padding(.horizontal, 24).padding(.vertical, 14)
            if pages.isEmpty {
                Text("No bookmarks yet. Press B on a page to add one.").foregroundStyle(Theme.secondary).frame(maxHeight: .infinity)
            } else {
                ScrollViewReader { scroller in
                    ScrollView {
                        LazyVGrid(columns: [GridItem(.adaptive(minimum: 116, maximum: 150), spacing: 16)], spacing: 18) {
                            ForEach(pages, id: \.self) { cell($0) }
                        }
                        .padding(24)
                        .environment(\.layoutDirection, model.prefs.rightToLeft && !model.isStrip ? .rightToLeft : .leftToRight)
                    }
                    .onAppear { scroller.scrollTo(model.page, anchor: .center) }
                }
            }
        }
        .frame(maxWidth: .infinity, maxHeight: .infinity)
        .foregroundStyle(Theme.paper).background(Theme.ink)
        .environment(\.colorScheme, .dark)
    }

    private func cell(_ page: Int) -> some View {
        let here = model.currentPages.contains(page)
        return Button { model.panel = nil; model.go(to: page) } label: {
            VStack(spacing: 5) {
                if let thumbnails = model.thumbnails {
                    PageThumbnail(page: page, thumbnails: thumbnails).frame(height: 176)
                        .overlay { Rectangle().strokeBorder(here ? Theme.red : .clear, lineWidth: 3) }
                        .overlay(alignment: .topTrailing) { if model.bookmarks.contains(page) { Ribbon().frame(width: 12, height: 26).padding(.trailing, 14) } }
                }
                Text("\(page + 1)").font(.system(size: 11, weight: here ? .bold : .regular).monospacedDigit()).foregroundStyle(here ? Theme.red : Theme.paper.opacity(0.7))
            }
            .contentShape(.rect)
        }
        .buttonStyle(.plain).focusable(false).id(page).accessibilityLabel("Page \(page + 1)")
    }
}

struct GoToCard: View {
    @ObservedObject var model: ReaderModel
    @State private var text = ""
    @FocusState private var focused: Bool

    var body: some View {
        VStack(alignment: .leading, spacing: 14) {
            SectionTitle("Go to page")
            HStack(alignment: .firstTextBaseline, spacing: 8) {
                TextField("\(model.page + 1)", text: $text).textFieldStyle(.plain).focused($focused)
                    .font(.system(size: 34, weight: .heavy).monospacedDigit()).frame(width: 96)
                    .overlay(alignment: .bottom) { Theme.red.frame(height: 2) }
                    .onSubmit {
                        model.panel = nil
                        if let n = Int(text.trimmingCharacters(in: .whitespaces)) { model.go(to: n - 1) }
                    }
                    .accessibilityLabel("Page number")
                Text("of \(model.pageCount)").foregroundStyle(Theme.secondary)
            }
        }
        .padding(24)
        .onAppear { focused = true }
    }
}

private struct WordsButton: View {
    let model: ReaderModel
    @ObservedObject var words: WordLookup
    var body: some View {
        BarButton(icon: "character.book.closed", help: "Look up words under the pointer (U)", active: words.on) { model.toggleWords() }
    }
}

struct HelpCard: View {
    let close: () -> Void
    private var columns: [[(String, String)]] { [
        [("← →", "Turn page, as the book reads"), ("Space / ⇧Space", "Scroll then turn / go back"),
         ("Click edges", "Turn page"), ("Click centre", "Show or hide controls"), ("T", "All pages"), ("G", "Go to page"),
         ("B", "Bookmark"), ("N  P", "Next / previous volume"), ("Esc", "Leave full screen, then book")],
        [("F", "Full screen, OCR-friendly"), ("D", "One or two pages"), ("V", "Long strip"), ("R", "Reading direction"),
         ("W", "Fit width"), ("C", "Crop margins"), ("S", "Shift page pairing"), ("+  −  Z", "Zoom in, out, reset"),
         ("L", "Select text on the page"), ("⌘C  ⇧⌘C", "Copy page image / its text")]
            + (Uyomi.shared.available ? [("U", "Look up words under the pointer"), ("A", "Add the word to Anki")] : []),
    ] }

    var body: some View {
        VStack(alignment: .leading, spacing: 14) {
            SectionTitle("Shortcuts")
            HStack(alignment: .top, spacing: 36) {
                ForEach(columns, id: \.first!.0) { rows in
                    Grid(alignment: .leading, horizontalSpacing: 18, verticalSpacing: 7) {
                        ForEach(rows, id: \.0) { key, what in
                            GridRow { Text(key).fontWeight(.semibold); Text(what).foregroundStyle(.secondary) }
                        }
                    }
                }
            }
            Button("Close", action: close).buttonStyle(InkButton(outlined: true))
        }
        .padding(24)
    }
}

private extension View {
    /// Solid ink with a paper edge: always legible, over white pages or black margins.
    func panel() -> some View {
        foregroundStyle(Theme.paper).background(Theme.ink)
            .overlay { Rectangle().strokeBorder(Theme.paper, lineWidth: 2) }
            .environment(\.colorScheme, .dark)
    }

    /// Edge-to-edge control bar. Swallows clicks between buttons so they don't turn the page.
    func bar(atTop: Bool) -> some View {
        foregroundStyle(Theme.paper).background(Theme.ink, in: SlopedBar(atTop: atTop))
            .contentShape(SlopedBar(atTop: atTop)).onTapGesture {}
            .environment(\.colorScheme, .dark)
    }
}
