import AppKit
import SwiftUI
import TankoCore

/// The app's single window, with its own full screen.
///
/// macOS's native full screen moves a window to a separate Space, where many OCR and screenshot
/// overlays can't draw or get kicked back to the desktop. "Immersive" mode instead stretches this
/// ordinary window over the current desktop at the normal window level, so anything that floats
/// above normal windows keeps working on top of the page.
final class MainWindow: NSWindow, ObservableObject {
    @Published private(set) var isImmersive = false
    /// Height of the camera notch while immersive on a notched display, otherwise 0.
    @Published private(set) var notchHeight: CGFloat = 0
    /// Room for toolbars while immersive: clear of the notch, and of the menu bar when it slides in.
    var barInset: CGFloat { isImmersive ? max(notchHeight, 24) : 0 }
    private var savedFrame = NSRect.zero
    private var savedStyle: NSWindow.StyleMask = []
    private static let frameName = "TankoMain"

    override var canBecomeKey: Bool { true }
    override var canBecomeMain: Bool { true }

    init() {
        super.init(contentRect: NSRect(x: 0, y: 0, width: 1160, height: 820),
                   styleMask: [.titled, .closable, .miniaturizable, .resizable], backing: .buffered, defer: false)
        title = "Tankō"
        titlebarAppearsTransparent = true
        setReading(nil)
        isReleasedWhenClosed = false
        contentMinSize = NSSize(width: 720, height: 480)
        collectionBehavior = [.fullScreenNone, .managed]
        if !setFrameUsingName(Self.frameName) { center() }
        wireZoomButton()
        for name in [NSWindow.didMoveNotification, NSWindow.didEndLiveResizeNotification] {
            NotificationCenter.default.addObserver(self, selector: #selector(rememberFrame), name: name, object: self)
        }
        NotificationCenter.default.addObserver(
            self, selector: #selector(screensChanged),
            name: NSApplication.didChangeScreenParametersNotification, object: nil)
    }

    /// The title bar blends into whatever is below it: paper in the library, ink around a book.
    func setReading(_ bookTitle: String?) {
        title = bookTitle ?? "Tankō"
        titleVisibility = bookTitle == nil ? .hidden : .visible
        backgroundColor = bookTitle == nil ? Theme.nsBackground : Theme.nsInk
        appearance = bookTitle == nil ? nil : NSAppearance(named: .darkAqua)
    }

    private func wireZoomButton() {
        let button = standardWindowButton(.zoomButton)
        button?.target = self
        button?.action = #selector(toggleImmersive)
    }

    @objc private func rememberFrame() {
        if !isImmersive { saveFrame(usingName: Self.frameName) }
    }

    @objc private func screensChanged() {
        if isImmersive, let screen = screen ?? NSScreen.main {
            notchHeight = screen.safeAreaInsets.top
            setFrame(screen.frame, display: true)
        }
    }

    @objc func toggleImmersive() {
        if isImmersive {
            NSApp.presentationOptions = []
            styleMask = savedStyle
            isImmersive = false
            notchHeight = 0
            setFrame(savedFrame, display: true)
            wireZoomButton()
        } else {
            guard let screen = screen ?? NSScreen.main else { return }
            savedFrame = frame
            savedStyle = styleMask
            isImmersive = true
            notchHeight = screen.safeAreaInsets.top
            // Auto-hide, not hide: menu bar OCR tools stay reachable at the top edge.
            NSApp.presentationOptions = [.autoHideDock, .autoHideMenuBar]
            styleMask = .borderless
            setFrame(screen.frame, display: true)
        }
        makeKeyAndOrderFront(nil)
    }

    /// The system's own command and shortcut use the same full screen, so there is only one way in and out.
    override func toggleFullScreen(_ sender: Any?) { toggleImmersive() }

    // AppKit would otherwise push the window below the menu bar.
    override func constrainFrameRect(_ frameRect: NSRect, to screen: NSScreen?) -> NSRect {
        isImmersive ? frameRect : super.constrainFrameRect(frameRect, to: screen)
    }
}

enum Route: Hashable { case work(String), artist(String), folder([String]) }

@MainActor
final class AppState: ObservableObject {
    @Published var reader: ReaderModel?
    @Published var path: [Route] = []
    @Published var search = ""
    @Published var sheet: Sheet?
    @Published var searchRequests = 0

    func show(_ route: Route) { if path.last != route { path.append(route) } }
    func back() { if !path.isEmpty { path.removeLast() } }
}

struct RootView: View {
    @ObservedObject var state: AppState
    let library: LibraryStore
    let window: MainWindow

    var body: some View {
        // The library stays in place behind the reader, so closing a book returns to the same spot.
        ZStack {
            LibraryView(library: library, state: state, window: window)
                .opacity(state.reader == nil ? 1 : 0).disabled(state.reader != nil).accessibilityHidden(state.reader != nil)
            if let reader = state.reader {
                ReaderView(model: reader, library: library, window: window).id(ObjectIdentifier(reader))
            }
        }
    }
}

@MainActor
final class AppDelegate: NSObject, NSApplicationDelegate, NSMenuItemValidation, NSMenuDelegate {
    static let shared = AppDelegate()
    let state = AppState()
    lazy var library = LibraryStore()
    lazy var window = MainWindow()
    private let recentMenu = NSMenu(title: "Open Recent")

    func applicationDidFinishLaunching(_ notification: Notification) {
        cleanUpTemporaryFiles()
        NSApp.mainMenu = makeMenu()
        let host = NSHostingView(rootView: RootView(state: state, library: library, window: window))
        host.sizingOptions = []
        window.contentView = host
        window.makeKeyAndOrderFront(nil)
        window.makeFirstResponder(nil)
        NSApp.activate()
        NSEvent.addLocalMonitorForEvents(matching: .keyDown) { [unowned self] event in
            MainActor.assumeIsolated {
                guard event.window === self.window else { return event }
                if let reader = self.state.reader { return reader.handleKey(event) ? nil : event }
                return self.leaveFullScreen(event) ? nil : event
            }
        }
    }

    @objc func toggleFullScreen(_ sender: Any?) { window.toggleImmersive() }

    /// Esc in the library leaves full screen, unless it is clearing a search being typed.
    private func leaveFullScreen(_ event: NSEvent) -> Bool {
        guard event.keyCode == 53, window.isImmersive else { return false }
        if let field = window.firstResponder as? NSTextView, field.hasMarkedText() || !state.search.isEmpty { return false }
        window.toggleImmersive()
        return true
    }

    func applicationShouldTerminateAfterLastWindowClosed(_ sender: NSApplication) -> Bool { true }

    func applicationWillTerminate(_ notification: Notification) {
        state.reader?.close()
        library.saveNow()
        state.reader = nil
    }

    func application(_ application: NSApplication, open urls: [URL]) { open(urls: urls) }

    func open(urls: [URL]) {
        if let book = library.add(urls) { open(book) }
    }

    func open(_ book: Book) {
        state.reader?.close()
        state.sheet = nil
        library.quiet = true
        let first = state.reader == nil
        state.reader = ReaderModel(book: book, library: library)
        window.setReading(library.title(book))
        window.makeFirstResponder(nil)
        if first, UserDefaults.standard.bool(forKey: "openFullScreen"), !window.isImmersive { window.toggleImmersive() }
    }

    /// Full screen stays as it is: going back to the library is not a reason to leave it.
    @objc func closeBook() {
        state.reader?.close()
        state.reader = nil
        Uyomi.shared.stop()
        library.quiet = false
        window.setReading(nil)
    }

    @objc func addManga(_ sender: Any?) {
        let panel = NSOpenPanel()
        panel.canChooseDirectories = true
        panel.allowsMultipleSelection = true
        panel.message = "Choose manga files, or a folder that contains your manga."
        panel.prompt = "Add"
        panel.beginSheetModal(for: window) { response in
            if response == .OK { self.open(urls: panel.urls) }
        }
    }

    func locate(_ path: String) {
        let panel = NSOpenPanel()
        panel.canChooseDirectories = true
        panel.canChooseFiles = false
        panel.message = "Where is “\((path as NSString).lastPathComponent)” now?"
        panel.prompt = "Use This Folder"
        panel.beginSheetModal(for: window) { response in
            if response == .OK, let url = panel.url { self.library.relocate(path, to: url.standardizedFileURL.path) }
        }
    }

    @objc func refresh() { library.rescan() }
    @objc func find() {
        if state.reader != nil { closeBook() }
        state.searchRequests += 1
    }
    private func present(_ sheet: Sheet) {
        if state.reader != nil { closeBook() }
        state.sheet = sheet
    }
    @objc func showSettings() { present(.settings) }
    @objc func showDuplicates() { present(.duplicates) }
    @objc func showStatistics() { present(.statistics) }
    @objc func openRecent(_ item: NSMenuItem) { (item.representedObject as? Book).map(open) }

    // Reader commands; the menu shows them so nobody has to memorise the single-key versions.
    @objc func copyPage() { state.reader?.copyPages() }
    @objc func copyText() { state.reader?.copyText() }
    @objc func zoomIn() { state.reader.map { $0.setZoom($0.zoom * 1.25) } }
    @objc func zoomOut() { state.reader.map { $0.setZoom($0.zoom / 1.25) } }
    @objc func zoomReset() { state.reader?.setZoom(1) }
    @objc func showShortcuts() { state.reader?.panel = .help }
    @objc func showPages() { state.reader?.toggle(.pages) }
    @objc func goToPage() { state.reader?.toggle(.goTo) }
    @objc func toggleBookmark() { state.reader?.toggleBookmark() }
    @objc func toggleText() { state.reader?.toggleLiveText() }
    @objc func toggleWords() { state.reader?.toggleWords() }
    @objc func toggleCrop() { state.reader?.toggleCrop() }
    @objc func singlePage() { state.reader?.setMode(.single) }
    @objc func twoPages() { state.reader?.setMode(.double) }
    @objc func strip() { state.reader?.setMode(.strip) }
    @objc func toggleDirection() { state.reader?.toggleDirection() }
    @objc func fitWidth() { state.reader?.toggleFit() }
    @objc func shiftPairing() { state.reader?.shiftPairing() }
    @objc func nextVolume() { state.reader?.openNeighbour(1) }
    @objc func previousVolume() { state.reader?.openNeighbour(-1) }

    func validateMenuItem(_ item: NSMenuItem) -> Bool {
        if item.action == #selector(toggleFullScreen(_:)) {
            item.title = window.isImmersive ? "Exit Full Screen" : "Enter Full Screen"
            return true
        }
        guard let action = item.action else { return true }
        if action == #selector(toggleWords) {
            item.isHidden = !Uyomi.shared.available
            guard state.reader?.words.offered == true else { return false }
        }
        let always: Set<Selector> = [#selector(addManga(_:)), #selector(refresh), #selector(find),
                                     #selector(showSettings), #selector(showDuplicates), #selector(showStatistics), #selector(openRecent(_:))]
        if always.contains(action) { return true }
        guard let reader = state.reader else { return false }
        if action == #selector(closeBook) { return true }
        guard case .ready = reader.status else { return false }
        let p = reader.prefs
        let on: Bool? = switch action {
        case #selector(singlePage): p.mode == .single
        case #selector(twoPages): p.mode == .double
        case #selector(strip): p.mode == .strip
        case #selector(toggleDirection): p.rightToLeft
        case #selector(fitWidth): p.fitWidth
        case #selector(toggleCrop): p.crop == true
        case #selector(toggleText): reader.liveText
        case #selector(toggleWords): reader.words.active
        case #selector(toggleBookmark): reader.isBookmarked
        default: nil
        }
        if let on { item.state = on ? .on : .off }
        switch action {
        case #selector(shiftPairing): return p.mode == .double
        case #selector(toggleDirection), #selector(fitWidth), #selector(toggleCrop): return p.mode != .strip
        case #selector(nextVolume): return library.neighbour(of: reader.book, 1) != nil
        case #selector(previousVolume): return library.neighbour(of: reader.book, -1) != nil
        default: return true
        }
    }

    func menuNeedsUpdate(_ menu: NSMenu) {
        menu.removeAllItems()
        for book in library.recent {
            let item = NSMenuItem(title: library.title(book), action: #selector(openRecent(_:)), keyEquivalent: "")
            item.target = self
            item.representedObject = book
            menu.addItem(item)
        }
        if menu.items.isEmpty { menu.addItem(NSMenuItem(title: "Nothing Read Yet", action: nil, keyEquivalent: "")) }
    }

    private func makeMenu() -> NSMenu {
        let main = NSMenu()
        @discardableResult
        func menu(_ title: String, _ items: [NSMenuItem]) -> NSMenu {
            let holder = NSMenuItem(), menu = NSMenu(title: title)
            items.forEach { menu.addItem($0) }
            holder.submenu = menu
            main.addItem(holder)
            return menu
        }
        func system(_ title: String, _ action: Selector, _ key: String = "", _ mods: NSEvent.ModifierFlags = .command) -> NSMenuItem {
            let item = NSMenuItem(title: title, action: action, keyEquivalent: key)
            item.keyEquivalentModifierMask = mods
            return item
        }
        func item(_ title: String, _ action: Selector, _ key: String = "", _ mods: NSEvent.ModifierFlags = .command) -> NSMenuItem {
            let item = system(title, action, key, mods)
            item.target = self
            return item
        }
        let recent = NSMenuItem(title: "Open Recent", action: nil, keyEquivalent: "")
        recentMenu.delegate = self
        recent.submenu = recentMenu
        menu("Tankō", [
            system("About Tankō", #selector(NSApplication.orderFrontStandardAboutPanel(_:))),
            .separator(),
            item("Settings…", #selector(showSettings), ","),
            .separator(),
            system("Hide Tankō", #selector(NSApplication.hide(_:)), "h"),
            system("Hide Others", #selector(NSApplication.hideOtherApplications(_:)), "h", [.command, .option]),
            .separator(),
            system("Quit Tankō", #selector(NSApplication.terminate(_:)), "q"),
        ])
        menu("File", [
            item("Add Manga…", #selector(addManga(_:)), "o"), recent,
            item("Refresh Library", #selector(refresh), "r"),
            .separator(),
            item("Duplicates…", #selector(showDuplicates)), item("Reading Statistics…", #selector(showStatistics)),
            .separator(),
            item("Back to Library", #selector(closeBook), "l"),
            system("Close Window", #selector(NSWindow.performClose(_:)), "w"),
        ])
        menu("Edit", [
            system("Undo", Selector(("undo:")), "z"),
            system("Redo", Selector(("redo:")), "z", [.command, .shift]),
            .separator(),
            system("Cut", #selector(NSText.cut(_:)), "x"),
            system("Copy", #selector(NSText.copy(_:)), "c"),
            item("Copy Text on Page", #selector(copyText), "c", [.command, .shift]),
            system("Paste", #selector(NSText.paste(_:)), "v"),
            system("Select All", #selector(NSText.selectAll(_:)), "a"),
            .separator(),
            item("Find in Library…", #selector(find), "f"),
        ])
        menu("View", [
            item("Enter Full Screen", #selector(toggleFullScreen(_:)), "f", [.command, .control]),
            .separator(),
            item("Single Page", #selector(singlePage)), item("Two Pages", #selector(twoPages)), item("Long Strip", #selector(strip)),
            .separator(),
            item("Right to Left", #selector(toggleDirection)), item("Fit Width", #selector(fitWidth)),
            item("Crop Margins", #selector(toggleCrop)), item("Shift Page Pairing", #selector(shiftPairing)),
            item("Look Up Words Under the Pointer", #selector(toggleWords)),
            item("Select Text on Pages", #selector(toggleText), "t"),
            .separator(),
            item("Zoom In", #selector(zoomIn), "+"), item("Zoom Out", #selector(zoomOut), "-"), item("Actual Fit", #selector(zoomReset), "0"),
        ])
        menu("Go", [
            item("All Pages", #selector(showPages), "p", [.command, .shift]),
            item("Go to Page…", #selector(goToPage), "g"),
            item("Bookmark This Page", #selector(toggleBookmark), "d"),
            .separator(),
            item("Next Volume", #selector(nextVolume), "]"), item("Previous Volume", #selector(previousVolume), "["),
        ])
        NSApp.windowsMenu = menu("Window", [system("Minimize", #selector(NSWindow.performMiniaturize(_:)), "m")])
        NSApp.helpMenu = menu("Help", [item("Reader Shortcuts", #selector(showShortcuts))])
        return main
    }

    /// ⌘C reaches here through the responder chain when no text field or text selection wants it.
    @objc func copy(_ sender: Any?) { copyPage() }
}

MainActor.assumeIsolated {
    let app = NSApplication.shared
    app.delegate = AppDelegate.shared
    app.setActivationPolicy(.regular)
    app.run()
}
