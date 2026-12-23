// Draws Tankō's icon designs.
//   make-icon <design> <out.iconset>   writes an iconset for one design
//   make-icon --previews <folder>      writes a large PNG per design plus a comparison sheet
import AppKit

typealias C = CGContext
func rgb(_ hex: Int, _ a: CGFloat = 1) -> CGColor {
    CGColor(srgbRed: CGFloat(hex >> 16 & 255) / 255, green: CGFloat(hex >> 8 & 255) / 255, blue: CGFloat(hex & 255) / 255, alpha: a)
}
let ink = 0x17161A, paper = 0xFBF6EA, red = 0xE5372B
let tileRect = CGRect(x: 100, y: 100, width: 824, height: 824)
let tile = CGPath(roundedRect: tileRect, cornerWidth: 186, cornerHeight: 186, transform: nil)

func gradient(_ c: C, _ top: Int, _ bottom: Int) {
    let g = CGGradient(colorsSpace: nil, colors: [rgb(bottom), rgb(top)] as CFArray, locations: [0, 1])!
    c.drawLinearGradient(g, start: CGPoint(x: 512, y: 100), end: CGPoint(x: 512, y: 924), options: [])
}
func poly(_ pts: [(CGFloat, CGFloat)]) -> CGPath {
    let p = CGMutablePath(); p.addLines(between: pts.map { CGPoint(x: $0.0, y: $0.1) }); p.closeSubpath(); return p
}
func fill(_ c: C, _ p: CGPath, _ color: CGColor) { c.addPath(p); c.setFillColor(color); c.fillPath() }
func stroke(_ c: C, _ p: CGPath, _ color: CGColor, _ w: CGFloat) {
    c.addPath(p); c.setStrokeColor(color); c.setLineWidth(w); c.setLineJoin(.round); c.setLineCap(.round); c.strokePath()
}
func clipped(_ c: C, _ p: CGPath, _ body: () -> Void) { c.saveGState(); c.addPath(p); c.clip(); body(); c.restoreGState() }
func shadowed(_ c: C, _ blur: CGFloat, _ dy: CGFloat, _ a: CGFloat, _ body: () -> Void) {
    c.saveGState()
    // Shadows ignore the CTM, so scale them to the output size by hand.
    let k = c.ctm.a
    c.setShadow(offset: CGSize(width: 0, height: -dy * k), blur: blur * k, color: rgb(0, a))
    c.beginTransparencyLayer(auxiliaryInfo: nil); body(); c.endTransparencyLayer(); c.restoreGState()
}
/// Screentone: dots shrinking from `from` to `to` (radii) up the canvas.
func halftone(_ c: C, in r: CGRect, step: CGFloat, from: CGFloat, to: CGFloat, _ color: CGColor) {
    c.setFillColor(color)
    var row = 0, y = r.minY
    while y <= r.maxY {
        let radius = from + (to - from) * (y - r.minY) / r.height
        var x = r.minX + (row % 2 == 0 ? 0 : step / 2)
        while x <= r.maxX {
            if radius > 0.5 { c.fillEllipse(in: CGRect(x: x - radius, y: y - radius, width: radius * 2, height: radius * 2)) }
            x += step
        }
        y += step * 0.5; row += 1
    }
}
func glyph(_ s: String, size: CGFloat, center: CGPoint) -> CGPath {
    let font = CTFontCreateWithName("HiraginoSans-W8" as CFString, size, nil)
    var ch = Array(s.utf16), g = [CGGlyph](repeating: 0, count: ch.count)
    CTFontGetGlyphsForCharacters(font, &ch, &g, ch.count)
    let p = CTFontCreatePathForGlyph(font, g[0], nil)!, b = p.boundingBox
    var t = CGAffineTransform(translationX: center.x - b.midX, y: center.y - b.midY)
    return p.copy(using: &t)!
}
func openBook(_ c: C, y: CGFloat, half: CGFloat, height: CGFloat, art: Bool) {
    func page(_ s: CGFloat) -> CGPath {
        let p = CGMutablePath()
        p.move(to: CGPoint(x: 512, y: y))
        p.addCurve(to: CGPoint(x: 512 + s * half, y: y + 22), control1: CGPoint(x: 512 + s * half * 0.3, y: y + 62), control2: CGPoint(x: 512 + s * half * 0.7, y: y + 62))
        p.addLine(to: CGPoint(x: 512 + s * half, y: y + 22 + height))
        p.addCurve(to: CGPoint(x: 512, y: y + height), control1: CGPoint(x: 512 + s * half * 0.7, y: y + 62 + height), control2: CGPoint(x: 512 + s * half * 0.3, y: y + 62 + height))
        p.closeSubpath(); return p
    }
    for s in [CGFloat(-1), 1] { fill(c, page(s), rgb(s < 0 ? 0xFFFFFF : 0xEFE9DB)); stroke(c, page(s), rgb(ink), 20) }
}

// 1. A speech bubble holding vertical Japanese-style lines of text.
func bubble(_ c: C) {
    gradient(c, 0xF4523F, 0xD3261F)
    halftone(c, in: CGRect(x: 100, y: 100, width: 824, height: 430), step: 46, from: 15, to: 0, rgb(0x9E1512, 0.5))
    shadowed(c, 34, 14, 0.32) {
        let p = CGMutablePath()
        p.addEllipse(in: CGRect(x: 212, y: 300, width: 600, height: 500))
        fill(c, p, rgb(0xFFFFFF))
        fill(c, poly([(330, 400), (268, 205), (500, 330)]), rgb(0xFFFFFF))
    }
    for (x, h) in [(CGFloat(632), CGFloat(290)), (512, 290), (392, 170)] {
        stroke(c, poly([(x, 695), (x, 695 - h)]), rgb(ink), 50)
    }
}

// 2. A manga page: slanted panels, screentone, speed lines and one red panel.
func panels(_ c: C) {
    c.setFillColor(rgb(paper)); c.fill(tileRect)
    c.translateBy(x: 512, y: 512); c.scaleBy(x: 0.9, y: 0.9); c.translateBy(x: -512, y: -512)
    let top = poly([(168, 856), (856, 856), (856, 560), (168, 640)])
    let left = poly([(168, 600), (500, 562), (440, 168), (168, 168)])
    let right = poly([(540, 557), (856, 520), (856, 168), (480, 168)])
    clipped(c, top) {
        c.setFillColor(rgb(0xFFFFFF)); c.fill(tileRect)
        for i in 0..<40 {
            let a = CGFloat(i) / 40 * 2 * .pi, w: CGFloat = i % 2 == 0 ? 0.034 : 0.02
            let o = CGPoint(x: 560, y: 740)
            fill(c, poly([(o.x + cos(a) * 125, o.y + sin(a) * 85), (o.x + cos(a - w) * 700, o.y + sin(a - w) * 700), (o.x + cos(a + w) * 700, o.y + sin(a + w) * 700)]), rgb(ink))
        }
    }
    clipped(c, left) {
        c.setFillColor(rgb(0xFFFFFF)); c.fill(tileRect)
        halftone(c, in: CGRect(x: 160, y: 168, width: 350, height: 440), step: 44, from: 19, to: 3, rgb(ink))
    }
    fill(c, right, rgb(red))
    fill(c, CGPath(ellipseIn: CGRect(x: 585, y: 285, width: 215, height: 175), transform: nil), rgb(0xFFFFFF))
    fill(c, poly([(620, 330), (600, 228), (700, 300)]), rgb(0xFFFFFF))
    for p in [top, left, right] { stroke(c, p, rgb(ink), 22) }
}

// 3. Three tankōbon volumes on a shelf, with paper obi bands.
func volumes(_ c: C) {
    gradient(c, 0x31477E, 0x17213F)
    fill(c, CGPath(rect: CGRect(x: 100, y: 100, width: 824, height: 152), transform: nil), rgb(0x0F1730))
    func book(_ x: CGFloat, _ w: CGFloat, _ h: CGFloat, _ color: Int, _ dots: Int, tilt: CGFloat = 0) {
        c.saveGState(); c.translateBy(x: x + w, y: 252); c.rotate(by: tilt); c.translateBy(x: -w, y: 0)
        shadowed(c, 24, 6, 0.4) {
            fill(c, CGPath(roundedRect: CGRect(x: 0, y: 0, width: w, height: h), cornerWidth: 16, cornerHeight: 16, transform: nil), rgb(color))
        }
        c.setFillColor(rgb(paper)); c.fill(CGRect(x: 0, y: 62, width: w, height: 118))
        c.setFillColor(rgb(0xFFFFFF, 0.16)); c.fill(CGRect(x: 14, y: 0, width: 12, height: h))
        let mid = w / 2
        stroke(c, poly([(mid, h - 85), (mid, h - 265)]), rgb(paper), 34)
        for i in 0..<dots { fill(c, CGPath(ellipseIn: CGRect(x: mid - 14, y: 121 - 14 + (CGFloat(i) - CGFloat(dots - 1) / 2) * 38, width: 28, height: 28), transform: nil), rgb(color)) }
        c.restoreGState()
    }
    book(628, 156, 540, 0xE5372B, 1)
    book(466, 156, 540, 0xF2A93B, 2)
    book(238, 156, 540, 0x2FA58E, 3, tilt: -0.13)
}

// 4. An open book bursting with manga focus lines.
func impact(_ c: C) {
    c.setFillColor(rgb(0xFFD23F)); c.fill(tileRect)
    let o = CGPoint(x: 512, y: 520)
    for i in 0..<44 {
        let a = CGFloat(i) / 44 * 2 * .pi + 0.05, w: CGFloat = [0.045, 0.022, 0.034, 0.018][i % 4]
        let inner: CGFloat = [330, 385, 350, 400][i % 4]
        fill(c, poly([(o.x + cos(a) * inner, o.y + sin(a) * inner * 0.86), (o.x + cos(a - w) * 760, o.y + sin(a - w) * 760), (o.x + cos(a + w) * 760, o.y + sin(a + w) * 760)]), rgb(ink))
    }
    openBook(c, y: 330, half: 270, height: 330, art: true)
    let mark = poly([(330, 660), (408, 672), (392, 510), (350, 506)])
    fill(c, mark, rgb(red)); fill(c, CGPath(ellipseIn: CGRect(x: 345, y: 428, width: 54, height: 54), transform: nil), rgb(red))
    for (x, h) in [(CGFloat(710), CGFloat(210)), (640, 210), (570, 120)] { stroke(c, poly([(x, 640), (x, 640 - h)]), rgb(ink), 26) }
}

// 5. 単 (from 単行本, "tankōbon") inside capture brackets: reading plus OCR.
func capture(_ c: C) {
    gradient(c, 0x2B2A31, 0x131217)
    fill(c, glyph("単", size: 470, center: CGPoint(x: 512, y: 512)), rgb(paper))
    let a: CGFloat = 212, b: CGFloat = 812, l: CGFloat = 130
    for (x, y, dx, dy) in [(a, a, l, l), (b, a, -l, l), (a, b, l, -l), (b, b, -l, -l)] {
        let p = CGMutablePath()
        p.move(to: CGPoint(x: x + dx, y: y))
        p.addArc(tangent1End: CGPoint(x: x, y: y), tangent2End: CGPoint(x: x, y: y + dy), radius: 52)
        p.addLine(to: CGPoint(x: x, y: y + dy))
        stroke(c, p, rgb(red), 40)
    }
    stroke(c, tile, rgb(0xFFFFFF, 0.22), 10)  // faint rim so it shows on dark backgrounds
}

// ---- Minimal set: one idea each, flat colours, no texture. ----

func flat(_ c: C, _ hex: Int) { c.setFillColor(rgb(hex)); c.fill(tileRect) }

// 6. Just a speech bubble.
func quiet(_ c: C) {
    flat(c, paper)
    fill(c, CGPath(ellipseIn: CGRect(x: 262, y: 330, width: 500, height: 420), transform: nil), rgb(red))
    fill(c, poly([(345, 420), (312, 250), (500, 350)]), rgb(red))
}

// 7. An open spread: two facing pages.
func spread(_ c: C) {
    flat(c, red)
    fill(c, poly([(496, 312), (496, 662), (252, 732), (252, 382)]), rgb(0xFFFFFF))
    fill(c, poly([(528, 312), (528, 662), (772, 732), (772, 382)]), rgb(0xFFFFFF))
}

// 8. The icon is the book: a cover with its paper obi band.
func obi(_ c: C) {
    flat(c, red)
    c.setFillColor(rgb(paper)); c.fill(CGRect(x: 100, y: 230, width: 824, height: 210))
}

// 9. A page cut into three panels by its gutters.
func gutters(_ c: C) {
    flat(c, paper)
    fill(c, poly([(558, 577), (984, 640), (984, 40), (470, 40)]), rgb(red))
    stroke(c, poly([(40, 500), (984, 640)]), rgb(ink), 58)
    stroke(c, poly([(558, 566), (470, 40)]), rgb(ink), 58)
}

// 10. The "ō" of Tankō.
func macron(_ c: C) {
    flat(c, paper)
    c.setStrokeColor(rgb(ink)); c.setLineWidth(84)
    c.strokeEllipse(in: CGRect(x: 347, y: 267, width: 330, height: 330))
    fill(c, CGPath(rect: CGRect(x: 342, y: 716, width: 340, height: 78), transform: nil), rgb(red))
}

let designs: [(name: String, draw: (C) -> Void)] = [
    ("1-Bubble", bubble), ("2-Panels", panels), ("3-Volumes", volumes), ("4-Impact", impact), ("5-Capture", capture),
    ("6-Quiet", quiet), ("7-Spread", spread), ("8-Obi", obi), ("9-Gutters", gutters), ("10-Macron", macron),
]

func bitmap(_ w: Int, _ h: Int, _ body: (C) -> Void) -> CGImage {
    let c = CGContext(data: nil, width: w, height: h, bitsPerComponent: 8, bytesPerRow: 0,
                      space: CGColorSpace(name: CGColorSpace.sRGB)!, bitmapInfo: CGImageAlphaInfo.premultipliedLast.rawValue)!
    c.interpolationQuality = .high
    body(c)
    return c.makeImage()!
}
func icon(_ draw: @escaping (C) -> Void, _ px: Int) -> CGImage {
    bitmap(px, px) { c in
        c.scaleBy(x: CGFloat(px) / 1024, y: CGFloat(px) / 1024)
        shadowed(c, 22, 10, 0.3) { clipped(c, tile) { draw(c) } }
    }
}
func save(_ image: CGImage, _ path: String) throws {
    try NSBitmapImageRep(cgImage: image).representation(using: .png, properties: [:])!.write(to: URL(fileURLWithPath: path))
}

let args = CommandLine.arguments
guard args.count == 3 else { print("usage: make-icon <design>|--previews <out>"); exit(2) }
try FileManager.default.createDirectory(atPath: args[2], withIntermediateDirectories: true)
if args[1] == "--previews" {
    for d in designs { try save(icon(d.draw, 1024), "\(args[2])/\(d.name).png") }
    for (sheetName, set) in [("Compare", designs.prefix(5)), ("Compare-Minimal", designs.suffix(5))] {
    let sheet = bitmap(2000, 1000) { c in
        c.setFillColor(rgb(0xF2F2F4)); c.fill(CGRect(x: 0, y: 500, width: 2000, height: 500))
        c.setFillColor(rgb(0x232326)); c.fill(CGRect(x: 0, y: 0, width: 2000, height: 500))
        NSGraphicsContext.current = NSGraphicsContext(cgContext: c, flipped: false)
        for (i, d) in set.enumerated() {
            let x = CGFloat(i) * 390 + 40
            for y in [CGFloat(0), 500] {
                c.draw(icon(d.draw, 320), in: CGRect(x: x, y: y + 160, width: 320, height: 320))
                c.draw(icon(d.draw, 96), in: CGRect(x: x + 60, y: y + 50, width: 96, height: 96))
                c.draw(icon(d.draw, 48), in: CGRect(x: x + 175, y: y + 74, width: 48, height: 48))
                c.draw(icon(d.draw, 32), in: CGRect(x: x + 240, y: y + 82, width: 32, height: 32))
                (d.name.replacingOccurrences(of: "-", with: "  ") as NSString).draw(at: CGPoint(x: x + 95, y: y + 12), withAttributes: [
                    .font: NSFont.systemFont(ofSize: 26, weight: .semibold), .foregroundColor: y == 0 ? NSColor.white : NSColor.black])
            }
        }
    }
    try save(sheet, "\(args[2])/\(sheetName).png")
    }
} else {
    guard let d = designs.first(where: { $0.name == args[1] }) else { print("unknown design \(args[1])"); exit(2) }
    for s in [16, 32, 128, 256, 512] {
        try save(icon(d.draw, s), "\(args[2])/icon_\(s)x\(s).png")
        try save(icon(d.draw, s * 2), "\(args[2])/icon_\(s)x\(s)@2x.png")
    }
}
