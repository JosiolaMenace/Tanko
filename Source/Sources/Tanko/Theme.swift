import AppKit
import SwiftUI
import TankoCore

/// The icon's language: paper, ink, one red, and gutters cut at a slight slant. Flat, no blur.
enum Theme {
    static let paper = Color(hex: 0xFBF6EA)
    static let ink = Color(hex: 0x17161A)
    static let red = Color(hex: 0xE5372B)

    static let nsBackground = dynamic(light: 0xFBF6EA, dark: 0x17161A)
    static let nsInk = NSColor(hex: 0x17161A)
    /// Paper in light mode, ink in dark mode.
    static let background = Color(nsColor: nsBackground)
    /// Text and lines: the opposite of `background`.
    static let line = Color(nsColor: dynamic(light: 0x17161A, dark: 0xFBF6EA))
    static let secondary = line.opacity(0.62)

    /// Slopes of the icon's two gutters.
    static let rise: CGFloat = 0.148, lean: CGFloat = 0.167

    private static func dynamic(light: Int, dark: Int) -> NSColor {
        NSColor(name: nil) { $0.bestMatch(from: [.aqua, .darkAqua]) == .darkAqua ? NSColor(hex: dark) : NSColor(hex: light) }
    }
}

extension NSColor {
    convenience init(hex: Int) {
        self.init(srgbRed: CGFloat(hex >> 16 & 255) / 255, green: CGFloat(hex >> 8 & 255) / 255,
                  blue: CGFloat(hex & 255) / 255, alpha: 1)
    }
}

extension Color { init(hex: Int) { self.init(nsColor: NSColor(hex: hex)) } }

/// A box whose sides lean like the icon's vertical gutter.
struct Slanted: Shape {
    func path(in r: CGRect) -> Path {
        let d = r.height * Theme.lean
        return Path { p in
            p.addLines([CGPoint(x: r.minX + d, y: r.minY), CGPoint(x: r.maxX, y: r.minY),
                        CGPoint(x: r.maxX - d, y: r.maxY), CGPoint(x: r.minX, y: r.maxY)])
            p.closeSubpath()
        }
    }
}

/// A full-width bar whose inner edge climbs gently to the right, like the icon's horizontal gutter.
struct SlopedBar: Shape {
    let atTop: Bool
    static let slope: CGFloat = 14
    func path(in r: CGRect) -> Path {
        Path { p in
            p.addLines(atTop
                ? [CGPoint(x: r.minX, y: r.minY), CGPoint(x: r.maxX, y: r.minY),
                   CGPoint(x: r.maxX, y: r.maxY - Self.slope), CGPoint(x: r.minX, y: r.maxY)]
                : [CGPoint(x: r.minX, y: r.minY + Self.slope), CGPoint(x: r.maxX, y: r.minY),
                   CGPoint(x: r.maxX, y: r.maxY), CGPoint(x: r.minX, y: r.maxY)])
            p.closeSubpath()
        }
    }
}

/// "Tankō", with the macron in red.
struct Wordmark: View {
    var size: CGFloat = 28
    var body: some View {
        HStack(spacing: 0) {
            Text("Tank")
            Text("o").overlay(alignment: .top) {
                Rectangle().fill(Theme.red).frame(width: size * 0.42, height: size * 0.12).offset(y: size * 0.17)
            }
        }
        .font(.system(size: size, weight: .heavy)).foregroundStyle(Theme.line)
        .accessibilityElement(children: .ignore).accessibilityLabel("Tankō").accessibilityAddTraits(.isHeader)
    }
}

struct SectionTitle: View {
    let text: String, note: String
    let action: (() -> Void)?
    @State private var hovering = false

    init(_ text: String, note: String = "", action: (() -> Void)? = nil) { (self.text, self.note, self.action) = (text, note, action) }

    var body: some View {
        let label = HStack(spacing: 8) {
            Slanted().fill(Theme.red).frame(width: 9, height: 15)
            Text(text).font(.system(size: 14, weight: .bold)).foregroundStyle(hovering ? Theme.red : Theme.line).lineLimit(1).minimumScaleFactor(0.75).layoutPriority(1).help(text)
            if !note.isEmpty { Text(note).font(.system(size: 12)).foregroundStyle(Theme.secondary).lineLimit(1) }
            if action != nil { Image(systemName: "chevron.right").font(.system(size: 9, weight: .bold)).foregroundStyle(hovering ? Theme.red : Theme.secondary) }
        }
        .contentShape(.rect)
        .accessibilityElement(children: .combine).accessibilityAddTraits(.isHeader)
        if let action { Button(action: action) { label }.buttonStyle(.plain).onHover { hovering = $0 } } else { label }
    }
}

/// Solid ink (or outlined) button that turns red under the pointer.
struct InkButton: ButtonStyle {
    var outlined = false
    func makeBody(configuration: Configuration) -> some View { Look(configuration: configuration, outlined: outlined) }

    private struct Look: View {
        let configuration: Configuration, outlined: Bool
        @State private var hovering = false
        var body: some View {
            configuration.label
                .font(.system(size: 13, weight: .semibold))
                .foregroundStyle(hovering ? .white : outlined ? Theme.line : Theme.background)
                .padding(.horizontal, 18).padding(.vertical, 8)
                .background {
                    Slanted().fill(hovering ? Theme.red : outlined ? .clear : Theme.line)
                    if outlined && !hovering { Slanted().stroke(Theme.line, lineWidth: 1.5) }
                }
                .contentShape(Slanted())
                .opacity(configuration.isPressed ? 0.75 : 1)
                .onHover { hovering = $0 }
        }
    }
}

/// Flat progress line: red over a faint track.
struct ProgressLine: View {
    let value: Double
    var body: some View {
        GeometryReader { geo in
            ZStack(alignment: .leading) {
                Theme.line.opacity(0.16)
                Theme.red.frame(width: geo.size.width * value)
            }
        }
        .frame(height: 4).accessibilityHidden(true)
    }
}

/// A red seal reading 読了, "finished reading".
struct ReadSeal: View {
    var body: some View {
        VStack(spacing: -1) { Text("読"); Text("了") }
            .font(.custom("HiraMinProN-W6", size: 13)).foregroundStyle(.white)
            .padding(.horizontal, 4).padding(.vertical, 5)
            .background(Theme.red)
            .rotationEffect(.degrees(4))
            .accessibilityHidden(true)
    }
}

extension Book {
    /// File name made pleasant to read: no "[group]" tags, no underscores.
    var displayTitle: String {
        let clean = title
            .replacingOccurrences(of: #"\[[^\]]*\]"#, with: " ", options: .regularExpression)
            .replacingOccurrences(of: "_", with: " ")
            .replacingOccurrences(of: #"\s+"#, with: " ", options: .regularExpression)
            .trimmingCharacters(in: .whitespaces)
        return clean.isEmpty ? title : clean
    }
}
