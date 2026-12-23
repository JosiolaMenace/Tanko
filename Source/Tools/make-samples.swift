// Draws numbered fake manga pages for testing. Usage: swift make-samples.swift outdir
import AppKit

let root = CommandLine.arguments[1]
func page(_ n: Int, _ w: Int, _ h: Int, to path: String) throws {
    let rep = NSBitmapImageRep(bitmapDataPlanes: nil, pixelsWide: w, pixelsHigh: h, bitsPerSample: 8,
        samplesPerPixel: 4, hasAlpha: true, isPlanar: false, colorSpaceName: .deviceRGB, bytesPerRow: 0, bitsPerPixel: 0)!
    NSGraphicsContext.current = NSGraphicsContext(bitmapImageRep: rep)
    let W = CGFloat(w), H = CGFloat(h)
    NSColor.white.setFill(); NSRect(x: 0, y: 0, width: W, height: H).fill()
    NSColor.black.setStroke()
    for r in [NSRect(x: 50, y: H * 0.55, width: W - 100, height: H * 0.4), NSRect(x: 50, y: 60, width: W * 0.42, height: H * 0.45),
              NSRect(x: W * 0.52, y: 60, width: W * 0.48 - 50, height: H * 0.45)] {
        NSColor(white: 0.9, alpha: 1).setFill()
        let p = NSBezierPath(rect: r); p.lineWidth = 8; p.fill(); p.stroke()
    }
    func text(_ s: String, _ size: CGFloat, _ x: CGFloat, _ y: CGFloat) {
        (s as NSString).draw(at: NSPoint(x: x, y: y), withAttributes: [.font: NSFont.systemFont(ofSize: size, weight: .bold)])
    }
    text("\(n)", 260, W / 2 - 90, H * 0.6)
    text("今日はいい天気ですね", 58, 90, H * 0.35)
    try FileManager.default.createDirectory(atPath: (path as NSString).deletingLastPathComponent, withIntermediateDirectories: true)
    try rep.representation(using: .jpeg, properties: [.compressionFactor: 0.8])!.write(to: URL(fileURLWithPath: path))
}
for i in 1...12 { try page(i, i == 6 ? 2200 : 1100, 1600, to: "\(root)/raw/ページ [\(i)].jpg") }
for i in 1...5 { try page(i, 800, 4000, to: "\(root)/manga/Webtoon/Episode 1/\(i).jpg") }
