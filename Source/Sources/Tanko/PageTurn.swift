import AppKit

/// How one page gives way to the next. Chosen in Settings.
enum PageTurn: String, CaseIterable {
    case slide = "Slide", fade = "Fade", none = "None"
    static let key = "pageTurn"

    static var chosen: PageTurn {
        let turn = UserDefaults.standard.string(forKey: key).flatMap(PageTurn.init) ?? .slide
        return turn == .slide && NSWorkspace.shared.accessibilityDisplayShouldReduceMotion ? .fade : turn
    }

    /// The side the new page comes from.
    enum Side { case left, right, top, bottom }

    @MainActor func play(on view: NSView, from side: Side) {
        guard self != .none, let layer = view.layer else { return }
        let transition = CATransition()
        transition.type = self == .slide ? .push : .fade
        switch side {
        case .left: transition.subtype = .fromLeft
        case .right: transition.subtype = .fromRight
        case .top: transition.subtype = layer.contentsAreFlipped() ? .fromBottom : .fromTop
        case .bottom: transition.subtype = layer.contentsAreFlipped() ? .fromTop : .fromBottom
        }
        transition.duration = self == .slide ? 0.3 : 0.22
        transition.timingFunction = CAMediaTimingFunction(controlPoints: 0.2, 0.7, 0.2, 1)
        layer.add(transition, forKey: "turn")
    }
}

/// A tab that comes out of the edge the next page will come from, and fills with red. Once it is full, letting go
/// turns the page.
final class TurnHint: NSView {
    private var side = PageTurn.Side.right
    private(set) var progress: CGFloat = 0
    private static let depth: CGFloat = 46, length: CGFloat = 128

    override var isFlipped: Bool { true }
    override func hitTest(_ point: NSPoint) -> NSView? { nil }

    func show(_ progress: CGFloat, side: PageTurn.Side, in area: CGRect) {
        layer?.removeAllAnimations()
        (self.progress, self.side) = (min(progress, 1), side)
        // The first few points of a swipe say nothing yet.
        let out = Self.depth * (1 - pow(1 - min(max((progress - 0.08) / 0.6, 0), 1), 2))
        isHidden = out <= 0
        alphaValue = 1
        let (d, l) = (Self.depth, Self.length)
        switch side {
        case .left: frame = CGRect(x: area.minX + out - d, y: area.midY - l / 2, width: d, height: l)
        case .right: frame = CGRect(x: area.maxX - out, y: area.midY - l / 2, width: d, height: l)
        case .top: frame = CGRect(x: area.midX - l / 2, y: area.minY + out - d, width: l, height: d)
        case .bottom: frame = CGRect(x: area.midX - l / 2, y: area.maxY - out, width: l, height: d)
        }
        needsDisplay = true
    }

    func hide() {
        guard !isHidden, progress > 0 else { return }
        progress = 0
        NSAnimationContext.runAnimationGroup { $0.duration = 0.18; animator().alphaValue = 0 } completionHandler: {
            MainActor.assumeIsolated { if self.progress == 0 { self.isHidden = true } }
        }
    }

    override func draw(_ dirtyRect: NSRect) {
        guard let ctx = NSGraphicsContext.current?.cgContext else { return }
        // Drawn as for the right edge, then turned to the others.
        let (d, l) = (Self.depth, Self.length), lean = l * Theme.lean / 2
        func at(_ x: CGFloat, _ y: CGFloat) -> CGPoint {
            switch side {
            case .right: CGPoint(x: x, y: y)
            case .left: CGPoint(x: d - x, y: y)
            case .bottom: CGPoint(x: y, y: x)
            case .top: CGPoint(x: y, y: d - x)
            }
        }
        let shape = CGMutablePath()
        shape.addLines(between: [at(lean + 1, 1), at(d + 2, 1), at(d + 2, l - 1), at(1, l - 1)])
        shape.closeSubpath()
        ctx.addPath(shape); ctx.setFillColor(Theme.nsInk.cgColor); ctx.fillPath()
        ctx.saveGState()
        ctx.addPath(shape); ctx.clip()
        let red = CGMutablePath(), x = d * (1 - progress)
        red.addLines(between: [at(x + lean, 0), at(d + 2, 0), at(d + 2, l), at(x, l)])
        ctx.addPath(red); ctx.setFillColor(NSColor(hex: 0xE5372B).cgColor); ctx.fillPath()
        ctx.restoreGState()
        ctx.addPath(shape); ctx.setStrokeColor(NSColor(hex: 0xFBF6EA).cgColor); ctx.setLineWidth(2); ctx.strokePath()
        let c = CGPoint(x: d / 2 + 5, y: l / 2)
        ctx.addLines(between: [at(c.x - 4, c.y - 8), at(c.x + 4, c.y), at(c.x - 4, c.y + 8)])
        ctx.setLineWidth(3); ctx.setLineCap(.round); ctx.setLineJoin(.round); ctx.strokePath()
    }
}
