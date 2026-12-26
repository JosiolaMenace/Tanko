import SwiftUI

/// The highlighted word and its card, laid over the canvas.
struct WordLayer: View {
    @ObservedObject var words: WordLookup
    let model: ReaderModel

    var body: some View {
        if let shown = words.shown, let canvas = model.canvas {
            let marks = Self.joined(shown.word.boxes.compactMap(CGRect.init(box:))).compactMap { canvas.place($0, on: shown.page) }
            if let first = marks.first {
                ZStack(alignment: .topLeading) {
                    ForEach(marks.indices, id: \.self) { i in
                        Theme.red.opacity(0.28).frame(width: marks[i].width, height: marks[i].height).offset(x: marks[i].minX, y: marks[i].minY)
                    }
                    .allowsHitTesting(false)
                    Beside(word: marks.dropFirst().reduce(first) { $0.union($1) }, vertical: shown.vertical) {
                        WordCard(shown: shown, words: words)
                            .background {
                                GeometryReader { geo in
                                    let frame = geo.frame(in: .named("canvas"))
                                    Color.clear.onAppear { words.cardFrame = frame }.onChange(of: frame) { words.cardFrame = $1 }
                                }
                            }
                    }
                }
                .frame(maxWidth: .infinity, maxHeight: .infinity, alignment: .topLeading)
                .coordinateSpace(.named("canvas"))
            }
        }
    }

    /// One mark for each line instead of one for each character, so no seams show.
    static func joined(_ boxes: [CGRect]) -> [CGRect] {
        boxes.reduce(into: []) { found, box in
            if let last = found.last,
               (abs(last.midX - box.midX) < box.width / 2 && abs(last.maxY - box.minY) < box.height) ||
                (abs(last.midY - box.midY) < box.height / 2 && abs(last.maxX - box.minX) < box.width) {
                found[found.count - 1] = last.union(box)
            } else { found.append(box) }
        }
    }
}

/// Puts the card next to the word without covering it: at the side of a column, under a line, wherever there is room.
private struct Beside: Layout {
    let word: CGRect, vertical: Bool
    private let gap: CGFloat = 10, edge: CGFloat = 10

    func sizeThatFits(proposal: ProposedViewSize, subviews: Subviews, cache: inout ()) -> CGSize {
        proposal.replacingUnspecifiedDimensions()
    }

    func placeSubviews(in bounds: CGRect, proposal: ProposedViewSize, subviews: Subviews, cache: inout ()) {
        guard let card = subviews.first else { return }
        let size = card.sizeThatFits(.unspecified), word = word.offsetBy(dx: bounds.minX, dy: bounds.minY)
        let sides = [CGPoint(x: word.maxX + gap, y: word.minY), CGPoint(x: word.minX - gap - size.width, y: word.minY)]
        let rows = [CGPoint(x: word.minX, y: word.maxY + gap), CGPoint(x: word.minX, y: word.minY - gap - size.height)]
        let area = bounds.insetBy(dx: edge, dy: edge)
        let places = (vertical ? sides + rows : rows + sides).map { p in
            CGPoint(x: max(min(p.x, area.maxX - size.width), area.minX), y: max(min(p.y, area.maxY - size.height), area.minY))
        }
        let best = places.first { !CGRect(origin: $0, size: size).intersects(word) } ?? places[0]
        card.place(at: best, proposal: .unspecified)
    }
}

private struct WordCard: View {
    let shown: WordLookup.Shown
    let words: WordLookup
    @AppStorage("showKanji") private var showKanji = false
    @AppStorage(Rarity.key) private var rarity = Rarity.scale

    var body: some View {
        let word = shown.word
        VStack(alignment: .leading, spacing: 9) {
            HStack(alignment: .firstTextBaseline, spacing: 10) {
                Text(word.term).font(.system(size: 25, weight: .heavy)).fixedSize(horizontal: false, vertical: true)
                if !word.reading.isEmpty { Text(word.reading).font(.system(size: 15)).foregroundStyle(faint) }
                Spacer(minLength: 0)
                RarityMark(word: word, style: rarity)
            }
            let notes = [word.original.isEmpty ? "" : word.original + (word.inflection.isEmpty ? "" : " · " + word.inflection), word.note].filter { !$0.isEmpty }
            if !notes.isEmpty { Text(notes.joined(separator: " · ")).font(.system(size: 12)).foregroundStyle(faint) }

            VStack(alignment: .leading, spacing: 4) {
                ForEach(word.senses.indices, id: \.self) { i in
                    HStack(alignment: .firstTextBaseline, spacing: 7) {
                        if word.senses.count > 1 { Text("\(i + 1)").font(.system(size: 11, weight: .bold)).foregroundStyle(Theme.red) }
                        Text(word.senses[i]).font(.system(size: 14)).fixedSize(horizontal: false, vertical: true)
                    }
                }
                if word.more > 0 { Text("+ \(word.more)").font(.system(size: 11)).foregroundStyle(faint) }
            }
            if !word.second.isEmpty { Text(word.second).font(.system(size: 12.5)).foregroundStyle(faint).fixedSize(horizontal: false, vertical: true) }

            if let example = word.example {
                HStack(spacing: 9) {
                    Theme.red.frame(width: 3)
                    VStack(alignment: .leading, spacing: 2) {
                        example.text.reduce(Text("")) { $0 + ($1.marked ? Text($1.text).bold().foregroundColor(Theme.red) : Text($1.text)) }.font(.system(size: 14))
                        if !example.translation.isEmpty { Text(example.translation).font(.system(size: 11.5)).foregroundStyle(faint) }
                    }
                    .fixedSize(horizontal: false, vertical: true)
                }
                .fixedSize(horizontal: false, vertical: true)
            }

            if showKanji && !word.kanji.isEmpty {
                VStack(alignment: .leading, spacing: 6) {
                    ForEach(word.kanji, id: \.kanji) { kanji in
                        HStack(alignment: .firstTextBaseline, spacing: 10) {
                            Text(kanji.kanji).font(.system(size: 20, weight: .bold))
                            VStack(alignment: .leading, spacing: 1) {
                                kanji.readings.enumerated().reduce(Text("")) {
                                    $0 + Text($1.offset > 0 ? " · " : "") + ($1.element.marked ? Text($1.element.text).bold().foregroundColor(Theme.red) : Text($1.element.text))
                                }.font(.system(size: 12.5))
                                Text(kanji.meaning).font(.system(size: 11)).foregroundStyle(faint)
                            }
                        }
                    }
                }
            }

            if !word.others.isEmpty {
                HStack(spacing: 12) {
                    ForEach(word.others, id: \.index) { other in
                        CardLink(other.label) { words.choose(other) }.help("Show this word instead")
                    }
                }
            }
            footer(word)
        }
        .foregroundStyle(Theme.paper)
        .padding(.horizontal, 16).padding(.vertical, 13)
        .frame(width: 330, alignment: .leading)
        .background(Theme.ink)
        .overlay { Rectangle().strokeBorder(Theme.paper, lineWidth: 2) }
        .contentShape(.rect).onTapGesture {}
        .environment(\.colorScheme, .dark)
    }

    private var faint: Color { Theme.paper.opacity(0.62) }

    private func footer(_ word: Uyomi.Word) -> some View {
        let anki = shown.anki
        return VStack(alignment: .leading, spacing: 6) {
            if let line = message(anki) { Text(line).font(.system(size: 11.5)).foregroundStyle(faint).fixedSize(horizontal: false, vertical: true) }
            HStack(spacing: 14) {
                switch anki.status {
                case "adding": Text("Adding…").foregroundStyle(faint)
                case "added", "present":
                    CardLink("In Anki", icon: "checkmark") { words.showInAnki() }.help("Show it in Anki")
                case "duplicate" where anki.forceable == true: CardLink("Add Again", icon: "plus") { words.addToAnki() }
                case "duplicate": Text("In Anki").foregroundStyle(faint)
                default: CardLink("Add to Anki", icon: "plus") { words.addToAnki() }.help("Add to Anki with this sentence (A)")
                }
                if word.audio { CardLink("Listen", icon: "play.fill") { words.play() } }
                Spacer(minLength: 0)
                if !word.kanji.isEmpty { CardLink("Kanji", icon: showKanji ? "chevron.up" : "chevron.down") { showKanji.toggle() } }
            }
            .font(.system(size: 12, weight: .semibold))
        }
        .padding(.top, 2)
    }

    private func message(_ anki: Uyomi.Anki) -> String? {
        switch anki.status {
        case "error": return anki.message ?? "It couldn’t be added."
        case "duplicate": return "Already in Anki" + ((anki.source ?? "").isEmpty ? "." : " (\(anki.source!)).")
        default: return nil
        }
    }
}

/// How the card says how common a word is.
enum Rarity: String, CaseIterable {
    case scale = "From 1 to 10", rank = "Rank", word = "In words"
    static let key = "rarity"
}

private struct RarityMark: View {
    let word: Uyomi.Word, style: Rarity

    var body: some View {
        Group {
            if style == .rank, let rank = word.rank {
                badge("#" + rank.formatted(.number.locale(Locale(identifier: "en_US"))))
            } else if style != .word, let level = word.rarity {
                HStack(spacing: 7) {
                    RarityScale(level: level).alignmentGuide(.firstTextBaseline) { $0[.bottom] }
                    HStack(alignment: .firstTextBaseline, spacing: 1) {
                        Text("\(level)").font(.system(size: 15, weight: .heavy))
                        Text("/10").font(.system(size: 10.5, weight: .semibold)).foregroundStyle(Theme.paper.opacity(0.62))
                    }
                }
            } else if word.common != nil {
                badge(word.commonLabel)
            }
        }
        .fixedSize()
        .help(details)
        .accessibilityElement(children: .ignore).accessibilityLabel(details)
    }

    private func badge(_ text: String) -> some View {
        let solid = (word.common ?? 2) < 2
        return Text(text).font(.system(size: 10.5, weight: .bold).monospacedDigit()).lineLimit(1)
            .padding(.horizontal, 9).padding(.vertical, 3)
            .foregroundStyle(solid ? Theme.ink : Theme.paper)
            .background { if solid { Slanted().fill(Theme.paper) } else { Slanted().stroke(Theme.paper.opacity(0.62), lineWidth: 1) } }
    }

    private var details: String {
        [word.commonLabel, word.rarity.map { "rarity \($0) out of 10" }, word.rank.map { "number \($0.formatted(.number.locale(Locale(identifier: "en_US")))) among the most used words" }]
            .compactMap { $0 }.filter { !$0.isEmpty }.joined(separator: " · ")
    }
}

/// Ten small leaning panels that fill up, the last one in red.
struct RarityScale: View {
    let level: Int
    var body: some View {
        HStack(spacing: 0) {
            ForEach(1...10, id: \.self) { i in
                Slanted().fill(i == level ? Theme.red : Theme.paper.opacity(i < level ? 1 : 0.24)).frame(width: 6, height: 12)
            }
        }
    }
}

private struct CardLink: View {
    let title: String, icon: String?, action: () -> Void
    @State private var hovering = false

    init(_ title: String, icon: String? = nil, action: @escaping () -> Void) { (self.title, self.icon, self.action) = (title, icon, action) }

    var body: some View {
        Button(action: action) {
            HStack(spacing: 5) {
                if let icon { Image(systemName: icon).font(.system(size: 10, weight: .bold)) }
                Text(title).lineLimit(1)
            }
            .font(.system(size: 12, weight: .semibold))
            .foregroundStyle(hovering ? Theme.red : Theme.paper)
            .contentShape(.rect)
        }
        .buttonStyle(.plain).onHover { hovering = $0 }
    }
}
