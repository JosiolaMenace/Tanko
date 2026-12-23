import CoreGraphics

public enum Margins {
    /// The part of a page inside its empty border, as fractions (origin top left). The whole page when unsure.
    public static func content(of image: CGImage) -> CGRect {
        let whole = CGRect(x: 0, y: 0, width: 1, height: 1)
        let w = 200, h = max(1, min(600, image.height * 200 / max(image.width, 1)))
        var px = [UInt8](repeating: 0, count: w * h)
        let drawn = px.withUnsafeMutableBytes { buffer -> Bool in
            guard let ctx = CGContext(data: buffer.baseAddress, width: w, height: h, bitsPerComponent: 8, bytesPerRow: w,
                                      space: CGColorSpaceCreateDeviceGray(), bitmapInfo: CGImageAlphaInfo.none.rawValue) else { return false }
            ctx.interpolationQuality = .medium
            ctx.draw(image, in: CGRect(x: 0, y: 0, width: w, height: h))
            return true
        }
        guard drawn else { return whole }
        let corners = [px[w + 1], px[2 * w - 2], px[(h - 2) * w + 1], px[(h - 1) * w - 2]].map(Int.init)
        guard corners.max()! - corners.min()! < 40 else { return whole }   // art bleeds off the page
        let paper = corners.reduce(0, +) / 4
        func busy(_ i: Int) -> Bool { abs(Int(px[i]) - paper) > 40 }
        // A few stray pixels (dust, page edge shadows) don't count as content.
        func row(_ y: Int) -> Bool { (0..<w).reduce(0) { $0 + (busy(y * w + $1) ? 1 : 0) } > w / 50 }
        func column(_ x: Int) -> Bool { (0..<h).reduce(0) { $0 + (busy($1 * w + x) ? 1 : 0) } > h / 50 }
        guard let top = (0..<h).first(where: row), let bottom = (0..<h).last(where: row),
              let left = (0..<w).first(where: column), let right = (0..<w).last(where: column),
              // Never cut more than a quarter from a side: that is composition, not margin.
              top < h / 4, bottom > h * 3 / 4, left < w / 4, right > w * 3 / 4 else { return whole }
        let pad = 0.01
        let x0 = max(0, Double(left) / Double(w) - pad), y0 = max(0, Double(top) / Double(h) - pad)
        let x1 = min(1, Double(right + 1) / Double(w) + pad), y1 = min(1, Double(bottom + 1) / Double(h) + pad)
        return CGRect(x: x0, y: y0, width: x1 - x0, height: y1 - y0)
    }
}
