import AppKit
import VisionKit

/// Apple's on-device text recognition, which reads vertical Japanese.
@MainActor
final class PageText {
    static let shared = PageText()
    static var supported: Bool { ImageAnalyzer.isSupported }
    private let analyzer = ImageAnalyzer()
    private var done: [String: ImageAnalysis] = [:]
    private var order: [String] = []

    func analysis(of image: CGImage, key: String, language: String?) async -> ImageAnalysis? {
        if let hit = done[key] { return hit }
        var configuration = ImageAnalyzer.Configuration([.text])
        configuration.locales = [language ?? "ja"] + (language == "en" ? [] : ["en"])
        guard let result = try? await analyzer.analyze(image, orientation: .up, configuration: configuration) else { return nil }
        if done[key] == nil { order.append(key) }
        done[key] = result
        while order.count > 30 { done[order.removeFirst()] = nil }
        return result
    }
}
