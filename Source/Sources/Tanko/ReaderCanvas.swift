import AppKit
import SwiftUI
import VisionKit

/// One page. Drawn at native screen resolution with high-quality scaling so text stays crisp for OCR.
private final class PageView: NSView {
    var image: CGImage? { didSet { if image !== oldValue { needsDisplay = true } } }
    /// Visible fraction of the page, origin top left; smaller than the page when margins are cropped.
    var part = CGRect(x: 0, y: 0, width: 1, height: 1) { didSet { if part != oldValue { needsDisplay = true; needsLayout = true } } }
    var text: ImageAnalysisOverlayView? {
        didSet {
            oldValue?.removeFromSuperview()
            if let text { addSubview(text); needsLayout = true }
        }
    }
    override var isOpaque: Bool { false }

    override init(frame: NSRect) {
        super.init(frame: frame)
        clipsToBounds = true
    }
    required init?(coder: NSCoder) { fatalError() }

    /// Where the entire page would lie, given that only `part` of it fills the bounds.
    private var pageRect: CGRect {
        let w = bounds.width / part.width, h = bounds.height / part.height
        return CGRect(x: -part.minX * w, y: -(1 - part.maxY) * h, width: w, height: h)
    }

    override func layout() {
        super.layout()
        if let text, text.frame != pageRect {
            text.frame = pageRect
            text.setContentsRectNeedsUpdate()
        }
    }

    override func draw(_ dirtyRect: NSRect) {
        guard let ctx = NSGraphicsContext.current?.cgContext else { return }
        if let image {
            ctx.interpolationQuality = .high
            ctx.draw(image, in: pageRect)
        } else {
            ctx.setFillColor(CGColor(gray: 0.5, alpha: 0.12))
            ctx.fill(bounds)
        }
    }
}

private final class FlippedView: NSView { override var isFlipped: Bool { true } }

/// Lays out and scrolls pages, and turns mouse and trackpad input into page turns.
@MainActor
final class ReaderCanvas: NSScrollView {
    private let model: ReaderModel
    private let doc = FlippedView()
    private var pageViews: [Int: PageView] = [:]
    private var frames: [Int: CGRect] = [:]
    private var parts: [Int: CGRect] = [:]
    private var shownPages: [Int] = []
    private var lastSize = CGSize.zero

    private var swipe = CGPoint.zero
    private var swipeTurned = false
    private var swipeScrolled = false
    private var lastWheelTurn = Date.distantPast
    private var lastPan = Date.distantPast
    private var lastTurn = Date.distantPast
    /// How far two fingers travel before the page turns: a clear swipe, not a nudge.
    private let swipeToTurn: CGFloat = 140
    /// The share of the width, on each side, where a click turns the page.
    private let clickEdge: CGFloat = 0.15
    private let hint = TurnHint()
    private var turnedVertically = false
    private var dragStart: CGPoint?
    private var dragged = false

    init(model: ReaderModel) {
        self.model = model
        super.init(frame: .zero)
        drawsBackground = false
        contentView.drawsBackground = false
        hasVerticalScroller = true
        hasHorizontalScroller = true
        autohidesScrollers = true
        scrollerStyle = .overlay
        horizontalScrollElasticity = .none
        verticalScrollElasticity = .none
        automaticallyAdjustsContentInsets = false
        documentView = doc
        wantsLayer = true
        contentView.wantsLayer = true
        hint.wantsLayer = true
        hint.isHidden = true
        addSubview(hint, positioned: .above, relativeTo: contentView)
        contentView.postsBoundsChangedNotifications = true
        NotificationCenter.default.addObserver(
            self, selector: #selector(didScroll), name: NSView.boundsDidChangeNotification, object: contentView)
        model.canvas = self
    }

    required init?(coder: NSCoder) { fatalError() }

    // MARK: Layout

    override func layout() {
        super.layout()
        guard bounds.size != lastSize, bounds.width > 1, bounds.height > 1 else { return }
        let first = lastSize == .zero
        lastSize = bounds.size
        if first { showCurrentPage() } else { relayout(keeping: nil) }
    }

    /// `returning`: turning back lands where the page was left, at today's zoom.
    func showCurrentPage(returning: Bool = false) {
        guard lastSize != .zero else { return }
        model.words.close()
        computeFrames()
        if model.isStrip {
            scroll(to: CGPoint(x: (doc.frame.width - bounds.width) / 2, y: frames[model.page]?.minY ?? 0))
        } else if returning, let left = model.currentPages.compactMap({ leftAt[$0] }).first, frames[left.page] != nil {
            show(left, at: centre)
        } else {
            // Start where the eye starts: top right for right-to-left books.
            scroll(to: CGPoint(x: model.prefs.rightToLeft ? doc.frame.width : 0, y: 0))
        }
        updatePages()
    }

    /// Called just before another page is shown: the one on screen gives way to it from the side it comes from.
    func animateTurn(_ delta: Int) {
        swipe = .zero
        hint.hide()
        guard Date().timeIntervalSince(lastTurn) > 0.2 else { lastTurn = Date(); return }   // leafing fast: straight to the page
        lastTurn = Date()
        PageTurn.chosen.play(on: contentView, from: side(of: delta, vertical: turnedVertically))
    }

    private func side(of delta: Int, vertical: Bool) -> PageTurn.Side {
        if vertical { return delta > 0 ? .bottom : .top }
        return (delta > 0) != model.prefs.rightToLeft ? .right : .left
    }

    func zoomChanged(around point: CGPoint?) { relayout(keeping: point) }

    /// Re-lays out while keeping the content under `point` (viewport coordinates, default centre) in place.
    private func relayout(keeping point: CGPoint?) {
        model.words.close()
        let spot = spot(under: point ?? centre)
        computeFrames()
        if let spot { show(spot, at: point ?? centre) }
        updatePages()
    }

    /// A point of a page, as fractions of what is shown of it.
    private struct Spot { let page: Int, x: CGFloat, y: CGFloat }
    /// Where each page was when the reader turned to the next one.
    private var leftAt: [Int: Spot] = [:]
    private var centre: CGPoint { CGPoint(x: bounds.width / 2, y: bounds.height / 2) }

    /// Called before turning to the next page.
    func rememberSpot() {
        guard let spot = spot(under: centre) else { return }
        for page in model.currentPages { leftAt[page] = spot }
    }

    private func spot(under point: CGPoint) -> Spot? {
        let target = CGPoint(x: contentView.bounds.minX + point.x, y: contentView.bounds.minY + point.y)
        func distance(_ r: CGRect) -> CGFloat {
            hypot(max(r.minX - target.x, 0, target.x - r.maxX), max(r.minY - target.y, 0, target.y - r.maxY))
        }
        guard let (page, frame) = frames.min(by: { distance($0.value) < distance($1.value) }), frame.width > 0, frame.height > 0 else { return nil }
        return Spot(page: page, x: (target.x - frame.minX) / frame.width, y: (target.y - frame.minY) / frame.height)
    }

    private func show(_ spot: Spot, at point: CGPoint) {
        guard let frame = frames[spot.page] else { return }
        scroll(to: CGPoint(x: frame.minX + spot.x * frame.width - point.x, y: frame.minY + spot.y * frame.height - point.y))
    }

    private func computeFrames() {
        frames = [:]
        parts = [:]
        guard let sizes = model.source?.sizes else { return }
        let view = bounds.size
        let pixel = 1 / (window?.backingScaleFactor ?? 2)
        func snap(_ v: CGFloat) -> CGFloat { (v / pixel).rounded() * pixel }

        if model.isStrip {
            let width = snap(min(view.width, 860) * model.zoom)
            let docWidth = max(view.width, width)
            let x = snap((docWidth - width) / 2)
            var y: CGFloat = 0
            for (i, size) in sizes.enumerated() {
                let height = snap(width * size.height / size.width)
                frames[i] = CGRect(x: x, y: y, width: width, height: height)
                y += height
            }
            doc.setFrameSize(CGSize(width: docWidth, height: max(y, view.height)))
        } else {
            let pages = model.prefs.rightToLeft ? model.currentPages.reversed() : model.currentPages
            parts = model.visibleParts(pages)
            let aspects = pages.map { page -> CGFloat in
                let part = parts[page]?.size ?? CGSize(width: 1, height: 1)
                return sizes[page].width * part.width / (sizes[page].height * part.height)
            }
            let total = aspects.reduce(0, +)
            guard total > 0 else { return }
            let widthFit = view.width / total
            let height = (model.prefs.fitWidth ? widthFit : min(view.height, widthFit)) * model.zoom
            let docSize = CGSize(width: max(view.width, height * total), height: max(view.height, height))
            var x = (docSize.width - height * total) / 2
            let y = snap((docSize.height - height) / 2)
            for (page, aspect) in zip(pages, aspects) {
                // Snapped edges keep the two halves of a spread touching with no seam.
                let left = snap(x), right = snap(x + height * aspect)
                frames[page] = CGRect(x: left, y: y, width: right - left, height: snap(height))
                x += height * aspect
            }
            doc.setFrameSize(docSize)
        }
    }

    private func scroll(to point: CGPoint) {
        let x = min(max(point.x, 0), max(doc.frame.width - bounds.width, 0))
        let y = min(max(point.y, 0), max(doc.frame.height - bounds.height, 0))
        contentView.scroll(to: CGPoint(x: x, y: y))
        reflectScrolledClipView(contentView)
    }

    private func updatePages() {
        guard let loader = model.loader else { return }
        var show: [Int], want: [Int]
        if model.isStrip {
            let near = contentView.bounds.insetBy(dx: 0, dy: -bounds.height)
            show = frames.filter { $0.value.intersects(near) }.keys.sorted()
            let last = show.last ?? model.page
            want = show + [last + 1, last + 2].filter { $0 < model.pageCount }
        } else {
            show = model.currentPages
            let i = model.spreadIndex
            want = [i, i + 1, i - 1, i + 2].filter(model.spreads.indices.contains).flatMap { model.spreads[$0] }
        }
        let showing = Set(show)
        for (page, view) in pageViews where !showing.contains(page) {
            view.removeFromSuperview()
            pageViews[page] = nil
        }
        loader.want(want)
        for page in show {
            let view = pageViews[page] ?? {
                let view = PageView()
                view.layerContentsRedrawPolicy = .onSetNeedsDisplay
                doc.addSubview(view)
                pageViews[page] = view
                return view
            }()
            if let frame = frames[page], view.frame != frame {
                view.frame = frame
                view.needsDisplay = true
            }
            view.part = parts[page] ?? CGRect(x: 0, y: 0, width: 1, height: 1)
            view.image = loader[page]
            readText(page, view)
        }
        shownPages = show
        wantText()
    }

    // MARK: Word lookup

    /// The pages on screen, then the next two spreads.
    func wantText() {
        guard model.words.active else { return }
        let last = shownPages.max() ?? model.page
        model.words.want(shownPages + (last + 1...last + 4).filter { $0 < model.pageCount })
    }

    /// The page under a point of the canvas, and where on the page that is (fractions, from the top left).
    private func place(at point: CGPoint) -> (page: Int, at: CGPoint)? {
        let p = CGPoint(x: point.x + contentView.bounds.minX, y: point.y + contentView.bounds.minY)
        guard let (page, frame) = frames.first(where: { $0.value.contains(p) }) else { return nil }
        let part = parts[page] ?? CGRect(x: 0, y: 0, width: 1, height: 1)
        return (page, CGPoint(x: part.minX + (p.x - frame.minX) / frame.width * part.width,
                              y: part.minY + (p.y - frame.minY) / frame.height * part.height))
    }

    /// Where a part of a page, given as fractions, lies on the canvas.
    func place(_ box: CGRect, on page: Int) -> CGRect? {
        guard let frame = frames[page] else { return nil }
        let part = parts[page] ?? CGRect(x: 0, y: 0, width: 1, height: 1)
        let sx = frame.width / part.width, sy = frame.height / part.height
        return CGRect(x: frame.minX + (box.minX - part.minX) * sx - contentView.bounds.minX,
                      y: frame.minY + (box.minY - part.minY) * sy - contentView.bounds.minY, width: box.width * sx, height: box.height * sy)
    }

    func pageLoaded(_ page: Int) {
        guard let view = pageViews[page] else { return }
        // Margins are only known once the page has been seen.
        if model.prefs.crop == true, !model.isStrip { relayout(keeping: nil) }
        view.image = model.loader?[page]
        readText(page, view)
        wantText()
    }

    // MARK: Text selection

    func liveTextChanged() {
        for (page, view) in pageViews { if model.liveText { readText(page, view) } else { view.text = nil } }
    }

    private func readText(_ page: Int, _ view: PageView) {
        guard model.liveText, view.text == nil, let image = view.image else { return }
        let overlay = ImageAnalysisOverlayView()
        overlay.preferredInteractionTypes = .textSelection
        overlay.isSupplementaryInterfaceHidden = true
        overlay.delegate = self
        view.text = overlay
        Task { [weak overlay, weak model] in
            guard let model else { return }
            overlay?.analysis = await PageText.shared.analysis(of: image, key: "\(model.book.id)#\(page)", language: model.language)
        }
    }

    override func viewDidChangeBackingProperties() {
        super.viewDidChangeBackingProperties()
        if lastSize != .zero { relayout(keeping: nil) }
    }

    @objc private func didScroll() {
        model.words.close()
        guard model.isStrip, lastSize != .zero else { return }
        updatePages()
        let visible = contentView.bounds
        // The page a third of the way down is the one being read.
        let y = visible.minY + visible.height / 3
        if let page = frames.first(where: { $0.value.minY <= y && y < $0.value.maxY })?.key {
            model.scrolled(to: page, atEnd: visible.maxY >= doc.frame.height - 2)
        }
    }

    // MARK: Moving

    private func canMove(_ dx: CGFloat, _ dy: CGFloat) -> Bool {
        let v = contentView.bounds
        if abs(dy) >= abs(dx) { return dy < 0 ? v.maxY < doc.frame.height - 1 : dy > 0 && v.minY > 1 }
        return dx < 0 ? v.maxX < doc.frame.width - 1 : v.minX > 1
    }

    /// Scrolls within the page if there is more to see, otherwise turns it.
    func step(_ direction: CGFloat, amount: CGFloat) {
        guard canMove(0, -direction), !model.showEnd else { return model.turn(Int(direction)) }
        let origin = contentView.bounds.origin
        let y = min(max(origin.y + direction * bounds.height * amount, 0), doc.frame.height - bounds.height)
        NSAnimationContext.runAnimationGroup { ctx in
            ctx.duration = 0.18
            contentView.animator().setBoundsOrigin(CGPoint(x: origin.x, y: y))
        } completionHandler: { MainActor.assumeIsolated { self.reflectScrolledClipView(self.contentView) } }
    }

    override func scrollWheel(with event: NSEvent) {
        let dx = event.scrollingDeltaX, dy = event.scrollingDeltaY
        if event.modifierFlags.contains(.command) {
            let step = event.hasPreciseScrollingDeltas ? 0.005 : 0.1
            model.setZoom(model.zoom * exp(dy * step), around: viewportPoint(event))
            return
        }
        if model.isStrip && !model.showEnd {
            // Keep scrolling past the end to reach the next volume.
            if dy < 0 && !canMove(0, dy) && event.momentumPhase.isEmpty { model.turnPastEnd() }
            return super.scrollWheel(with: event)
        }

        let isGesture = !event.phase.isEmpty || !event.momentumPhase.isEmpty
        if event.phase == .began {
            // A swipe right after moving around the page still belongs to that movement.
            (swipe, swipeTurned, swipeScrolled) = (.zero, false, Date().timeIntervalSince(lastPan) < 0.35)
        }

        if isGesture {
            if swipeTurned { return }
            if !swipeScrolled, event.phase == .ended || event.phase == .cancelled {
                // The fingers lift: only now does the page turn, once, and what the swipe still carries is ignored.
                let (x, y) = (swipe.x, swipe.y)
                swipeTurned = true
                swipe = .zero
                hint.hide()
                if event.phase == .ended, max(abs(x), abs(y)) >= swipeToTurn { turn(byX: x, y: y) }
                return
            }
            if swipeScrolled || (canMove(dx, dy) && !takesBack(dx, dy)) {
                swipeScrolled = true
                hint.hide()
                if canMove(dx, dy) { lastPan = Date() }
                return super.scrollWheel(with: event)
            }
            guard event.momentumPhase.isEmpty else { return }
            swipe.x += dx
            swipe.y += dy
            let (delta, vertical) = direction(swipe.x, swipe.y), far = max(abs(swipe.x), abs(swipe.y))
            // However long the swipe, moving back a little is enough to change one's mind.
            let most = swipeToTurn * 1.15
            if far > most { swipe = CGPoint(x: swipe.x * most / far, y: swipe.y * most / far) }
            hint.show(model.canTurn(delta) ? far / swipeToTurn : 0, side: side(of: delta, vertical: vertical), in: bounds)
        } else if canMove(dx, dy) {
            super.scrollWheel(with: event)
            lastWheelTurn = Date()  // a short pause at the edge before the wheel starts turning pages
        } else if (dx != 0 || dy != 0) && Date().timeIntervalSince(lastWheelTurn) > 0.22 {
            lastWheelTurn = Date()
            turn(byX: dx, y: dy)
        }
    }

    /// Whether the fingers go back on the swipe under way.
    private func takesBack(_ dx: CGFloat, _ dy: CGFloat) -> Bool {
        abs(swipe.y) >= abs(swipe.x) ? abs(dy) >= abs(dx) && dy * swipe.y < 0 : abs(dx) > abs(dy) && dx * swipe.x < 0
    }

    private func turn(byX x: CGFloat, y: CGFloat) {
        let (delta, vertical) = direction(x, y)
        turnedVertically = vertical
        model.turn(delta)
        turnedVertically = false
    }

    private func direction(_ x: CGFloat, _ y: CGFloat) -> (delta: Int, vertical: Bool) {
        abs(y) >= abs(x) ? (y < 0 ? 1 : -1, true) : ((x < 0) != model.prefs.rightToLeft ? 1 : -1, false)
    }

    override func magnify(with event: NSEvent) {
        model.setZoom(model.zoom * (1 + event.magnification), around: viewportPoint(event))
    }

    override func smartMagnify(with event: NSEvent) {
        model.setZoom(model.zoom > 1.01 ? 1 : 2, around: viewportPoint(event))
    }

    // MARK: Mouse

    private func viewportPoint(_ event: NSEvent) -> CGPoint {
        let p = contentView.convert(event.locationInWindow, from: nil)
        return CGPoint(x: p.x - contentView.bounds.minX, y: p.y - contentView.bounds.minY)
    }

    override func hitTest(_ point: NSPoint) -> NSView? {
        guard let hit = super.hitTest(point) else { return nil }
        if hit is NSScroller { return hit }
        // Text takes the pointer only where there is text; everywhere else clicks still turn pages.
        if model.liveText, let window {
            for view in pageViews.values {
                guard let text = view.text, let superview else { continue }
                let p = text.convert(superview.convert(point, to: nil), from: nil)
                guard text.bounds.contains(p), window.contentView != nil else { continue }
                if text.hasActiveTextSelection || text.hasText(at: p) { return hit }
            }
        }
        return self
    }

    // Clicking back from an OCR popup or dictionary should only focus the window, not turn the page.
    override func acceptsFirstMouse(for event: NSEvent?) -> Bool { false }

    override func mouseDown(with event: NSEvent) {
        dragStart = event.locationInWindow
        dragged = false
    }

    override func mouseDragged(with event: NSEvent) {
        guard let start = dragStart else { return }
        let now = event.locationInWindow
        if !dragged && hypot(now.x - start.x, now.y - start.y) < 4 { return }
        dragged = true
        let origin = contentView.bounds.origin
        scroll(to: CGPoint(x: origin.x - event.deltaX, y: origin.y - event.deltaY))
    }

    override func mouseUp(with event: NSEvent) {
        defer { dragStart = nil }
        guard dragStart != nil, !dragged else { return }
        if let shown = model.words.shown {
            // While a word is looked up, a click never turns the page: on the word it does nothing, elsewhere it closes the card.
            if let at = place(at: viewportPoint(event)), at.page == shown.page,
               shown.word.boxes.contains(where: { CGRect(box: $0)?.contains(at.at) == true }) { return }
            return model.words.close()
        }
        let x = viewportPoint(event).x / bounds.width
        if model.isStrip || (clickEdge...1 - clickEdge).contains(x) { return model.toggleControls() }
        model.turn((x > 0.5) != model.prefs.rightToLeft ? 1 : -1)
    }

    override func menu(for event: NSEvent) -> NSMenu? {
        let point = doc.convert(event.locationInWindow, from: nil)
        let menu = NSMenu()
        func add(_ title: String, _ action: Selector, _ page: Int? = nil) {
            let item = NSMenuItem(title: title, action: action, keyEquivalent: "")
            item.target = self
            item.representedObject = page
            menu.addItem(item)
        }
        if let page = frames.first(where: { $0.value.contains(point) })?.key {
            add("Copy Page \(page + 1)", #selector(copyClicked), page)
            if PageText.supported { add("Copy Text on Page \(page + 1)", #selector(copyText), page) }
        }
        if !model.isStrip && model.currentPages.count == 2 { add("Copy Both Pages", #selector(copyClicked)) }
        menu.addItem(.separator())
        add(model.isBookmarked ? "Remove Bookmark" : "Bookmark This Page", #selector(bookmark))
        if let page = frames.first(where: { $0.value.contains(point) })?.key { add("Use Page \(page + 1) as Cover", #selector(cover), page) }
        menu.addItem(.separator())
        add("Show in Finder", #selector(reveal))
        return menu
    }

    @objc private func copyClicked(_ item: NSMenuItem) {
        model.copyPages((item.representedObject as? Int).map { [$0] })
    }

    @objc private func copyText(_ item: NSMenuItem) { model.copyText(item.representedObject as? Int) }
    @objc private func bookmark() { model.toggleBookmark() }
    @objc private func cover(_ item: NSMenuItem) { (item.representedObject as? Int).map(model.useAsCover) }
    @objc private func reveal() { NSWorkspace.shared.activateFileViewerSelecting([model.book.url]) }

    override func updateTrackingAreas() {
        super.updateTrackingAreas()
        trackingAreas.filter { $0.owner === self }.forEach(removeTrackingArea)
        addTrackingArea(NSTrackingArea(
            rect: .zero, options: [.mouseMoved, .mouseEnteredAndExited, .activeInKeyWindow, .inVisibleRect], owner: self))
    }

    override func mouseMoved(with event: NSEvent) {
        pointer(at: viewportPoint(event))
    }

    private func pointer(at point: CGPoint) {
        // While words can be looked up, the bars come only at the very edge: text near it stays readable.
        let tight = model.words.active && !model.controlsVisible
        let nearEdge = point.y < (tight ? 30 : 80) || point.y > bounds.height - (tight ? 30 : 96)
        model.mouseMoved(nearEdge: nearEdge)
        if nearEdge && model.controlsVisible && model.words.shown == nil { model.words.left() }
        else { model.words.moved(to: point, place: place(at: point)) }
    }

    override func mouseEntered(with event: NSEvent) {}
    override func mouseExited(with event: NSEvent) {
        // In full screen the space above the page is the notch's: the pointer is still asking for the bar.
        model.mouseMoved(nearEdge: AppDelegate.shared.window.isImmersive && viewportPoint(event).y <= 0)
        model.words.left()
    }
}

extension ReaderCanvas: ImageAnalysisOverlayViewDelegate {
    /// Selecting on one page clears the other, so ⌘C is never ambiguous.
    func textSelectionDidChange(_ overlayView: ImageAnalysisOverlayView) {
        guard overlayView.hasActiveTextSelection else { return }
        for view in pageViews.values where view.text !== overlayView && view.text?.hasActiveTextSelection == true { view.text?.resetSelection() }
    }
}

struct CanvasView: NSViewRepresentable {
    let model: ReaderModel
    func makeNSView(context: Context) -> ReaderCanvas { ReaderCanvas(model: model) }
    func updateNSView(_ view: ReaderCanvas, context: Context) {}
}
