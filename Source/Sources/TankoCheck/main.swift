// Lightweight checks (XCTest needs full Xcode).
//   swift run TankoCheck                 self-checks
//   swift run TankoCheck <book> ...      also opens each book and decodes every page
//   swift run TankoCheck --library <dir> also prints how a folder would be organised
import Foundation
import TankoCore

var failures = 0
func check<T: Equatable>(_ label: String, _ got: T, _ want: T) {
    if got != want { failures += 1; print("FAIL \(label): got \(got), want \(want)") }
}

let p = CGSize(width: 2, height: 3), w = CGSize(width: 4, height: 3)
check("cover alone, then pairs", Spreads.build(sizes: [p, p, p, p, p], double: true, solo: [0]), [[0], [1, 2], [3, 4]])
check("wide page stands alone", Spreads.build(sizes: [p, p, w, p, p], double: true, solo: [0]), [[0], [1], [2], [3, 4]])
check("shift pairing", Spreads.build(sizes: [p, p, p, p, p], double: true, solo: [0, 1]), [[0], [1], [2, 3], [4]])
check("single", Spreads.build(sizes: [p, w], double: false, solo: []), [[0], [1]])

func name(_ s: String) -> String {
    let n = NameParser.parse(s)
    return [n.name, n.volume.map { "v\(Numbers.text($0))" }, n.chapter.map { "c\(Numbers.text($0))" }, n.artists.isEmpty ? nil : n.artists.joined(separator: "+"),
            n.language, n.year.map(String.init), n.label.isEmpty ? nil : n.label, n.subtitle.isEmpty ? nil : "“\(n.subtitle)”"].compactMap { $0 }.joined(separator: "|")
}
for (file, want) in [
    ("[Group] Yotsuba v01 (2009)", "Yotsuba|v1|2009"), ("Chapter 12", "|c12"), ("20th Century Boys 03", "20th Century Boys|v3"),
    ("よつばと! 第5巻", "よつばと!|v5|ja"), ("One Piece Tome 12", "One Piece|v12"), ("Akira", "Akira"), ("Yotsubato_T3", "Yotsubato|v3"),
    ("[浅野いにお] おやすみプンプン 第03巻", "おやすみプンプン|v3|浅野いにお|ja"), ("Naruto - Ch. 10.5", "Naruto|c10.5"),
    ("Berserk T01 (Miura) (2004) [Digital-1699] [Manga FR] (PapriKa+)", "Berserk|v1|Miura|fr|2004"),
    ("GTO T21 (Fujisawa) (2019) [Digital-1417] (Goody) [Fixed]", "GTO|v21|Fujisawa|2019"),
    ("Le Journal De Mon Père - 02 - La Séparation - (Jirō Taniguchi) - [2560]", "Le Journal De Mon Père|v2|Jirō Taniguchi|“La Séparation”"),
    ("Le Monde d'Edena 1 - Sur l'Etoile", "Le Monde d'Edena|v1|“Sur l'Etoile”"), ("T03 - Ce qui est en haut", "|v3|“Ce qui est en haut”"),
    ("1976 - Arzach", "Arzach|1976"), ("One Piece v103 (2023) (Digital) (1r0n)", "One Piece|v103|2023"),
    ("Berserk v01 (Digital) (danke-Empire)", "Berserk|v1"), ("Eyeshield 21", "Eyeshield 21"), ("Eyeshield 21 - 05", "Eyeshield 21|v5"),
    ("[Urasawa Naoki] Monster vol.04", "Monster|v4|Urasawa Naoki"), ("Naruto v05 c040", "Naruto|v5|c40"),
    ("Dragon Ball Perfect Edition T02", "Dragon Ball|v2|Perfect Edition"), ("(一般コミック) [大場つぐみ×小畑健] DEATH NOTE 第07巻", "DEATH NOTE|v7|大場つぐみ+小畑健|ja"),
    ("Akira - Katsuhiro Otomo", "Akira|Katsuhiro Otomo"), ("第3話", "|c3|ja"), ("Death Note (Obata, Takeshi) (2006)", "Death Note|Takeshi Obata|2006"),
] { check("name of \(file)", name(file), want) }

for (a, b, same) in [("よつばと!", "Yotsubato", true), ("Bonne Nuit Punpun!", "Bonne nuit Punpun", true), ("ベルセルク", "Berserk", false),
                     ("L'Incal", "Avant l'Incal", false), ("Le Journal de mon père", "Journal de mon pere", true), ("Dr. Slump", "Dr Slump", true)] {
    check("key \(a) / \(b)", Names.key(a) == Names.key(b), same)
}
for (a, b, same) in [("Miura", "三浦建太郎", true), ("Kentaro Miura", "Miura Kentarō", true), ("Asano", "浅野いにお", true), ("Inio Asano", "浅野いにお", true),
                     ("Jiro Taniguchi", "Jirō Taniguchi", true), ("Kiyohiko Azuma", "あずまきよひこ", true), ("Miura", "Asano", false),
                     ("Naoki Urasawa", "Naoko Takeuchi", false), ("Akira Toriyama", "鳥山明", true)] {
    check("person \(a) / \(b)", Names.samePerson(a, b), same)
}
check("search typo", Names.matches(query: "berzerk", in: ["Berserk"]), true)
check("search romaji", Names.matches(query: "yotsuba", in: ["よつばと!"]), true)
check("search order", Names.matches(query: "asano punpun", in: ["Bonne nuit Punpun", "Inio Asano"]), true)
check("search miss", Names.matches(query: "naruto", in: ["Berserk", "Kentaro Miura"]), false)
check("missing", Numbers.ranges(Numbers.missing([1, 2, 5, 6, 9])), "3–4, 7–8")

func organise(_ paths: [String], _ fix: Corrections = .init()) -> Catalog {
    Catalog(books: paths.map { Book(url: URL(fileURLWithPath: "/r/" + $0), root: URL(fileURLWithPath: "/r")) }, corrections: fix, preferred: ["fr", "en"])
}
func shape(_ c: Catalog) -> [String] {
    c.works.map { w in "\(w.title) [\(w.artists.joined(separator: ", "))] " + w.editions.map { "\($0.language ?? "?"):\($0.books.count)" }.joined(separator: " ") }
}
let mine = organise([
    "French/Bonne nuit Punpun/Bonne Nuit Punpun! T01 (Asano) (2012) [Manga FR].cbz", "French/Bonne nuit Punpun/Bonne Nuit Punpun! T02 (Asano) (2012) [Manga FR].cbz",
    "Japanese/おやすみプンプン/[浅野いにお] おやすみプンプン 第01巻", "French/GTO - Great Teacher Onizuka/GTO T01 (Fujisawa) (2017).cbz", "French/GTO - Great Teacher Onizuka/GTO T02 (Fujisawa) (2017).cbz",
    "GTO v03.cbz", "BD/Moebius/L'Incal/T01 - L'incal noir.cbr", "BD/Moebius/L'Incal/HS - Les mystères.cbr", "BD/Moebius/Avant l'Incal/(Avant) T01 - Avant l'incal.cbr",
    "BD/Moebius/Arzak/1976 - Arzach", "BD/Moebius/Arzak/1977-1981 Arzach (rajout réedition)/couleur", "Japanese/よつばと!/[あずまきよひこ] よつばと! 第05巻/見開き",
    "Japanese/よつばと!/[あずまきよひこ] よつばと! 第05巻", "Yotsubato_T3.pdf", "Berserk T01 (Miura) (2004).cbz", "Berserck T02 (Miura) (2004).cbz", "ベルセルク 第03巻.zip",
])
check("organise", shape(mine), [
    "Arzak [Moebius] fr:2", "Avant l'Incal [Moebius] fr:1", "Berserk [Kentaro Miura] ja:3", "Bonne nuit Punpun [Inio Asano] fr:2 ja:1",
    "GTO - Great Teacher Onizuka [Toru Fujisawa] fr:3", "L'Incal [Moebius] fr:2", "よつばと! [Kiyohiko Azuma] ja:3",
])
check("mixed folder", shape(organise(["Stuff/Naruto v01.cbz", "Stuff/Naruto v02.cbz", "Stuff/Bleach v01.cbz", "Stuff/Foo.cbz"])),
      ["Bleach [Tite Kubo] ?:1", "Foo [] ?:1", "Naruto [Masashi Kishimoto] ?:2"])
check("folder named after the artist", shape(organise(["Books/Ren Asagiri/Paper Harbour v01 (Ren Asagiri) [EN].cbz", "Books/Ren Asagiri/Paper Harbour v02 (Ren Asagiri) [EN].cbz"])),
      ["Paper Harbour [Ren Asagiri] en:2"])
check("sequels stay apart", organise(["Dragon Ball/01.cbz", "Dragon Ball Z/01.cbz", "Dragon Ball Super/01.cbz"]).works.count, 3)
check("same title, other artist", organise(["Monster (Naoki Urasawa)/01.cbz", "Monster (John Smith)/01.cbz"]).works.count, 1)
let two = organise(["French/Bonne nuit Punpun/T01 (Asano) (2012).cbz", "Japanese/おやすみプンプン/第01巻"])
var fix = Corrections()
fix.apart = [two.works[0].groups]
check("separated by hand", organise(["French/Bonne nuit Punpun/T01 (Asano) (2012).cbz", "Japanese/おやすみプンプン/第01巻"], fix).works.count, 2)
let foo = ["French/Le Truc/T01 (Zed) (2012).cbz", "Japanese/なにか/第01巻"]
check("unrelated", organise(foo).works.count, 2)
fix = Corrections()
fix.together = [organise(foo).works.map(\.id)]
check("combined by hand", organise(foo, fix).works.count, 1)

var probe = Probe()
probe.apply(comicInfo: Data("<ComicInfo><Series>Foo</Series><Number>3</Number><Writer>A B, C D</Writer><LanguageISO>fr-FR</LanguageISO><Manga>YesAndRightToLeft</Manga></ComicInfo>".utf8))
check("ComicInfo", [probe.series ?? "", Numbers.text(probe.number ?? 0), probe.artists.joined(separator: "+"), probe.language ?? "", "\(probe.rightToLeft ?? false)"],
      ["Foo", "3", "A B+C D", "fr", "true"])

var arguments = Array(CommandLine.arguments.dropFirst())
if let i = arguments.firstIndex(of: "--library"), i + 1 < arguments.count {
    let start = Date()
    let books = Scanner.books(in: URL(fileURLWithPath: arguments[i + 1]))
    let scanned = Date()
    let c = Catalog(books: books, preferred: ["fr", "en"])
    print("\(books.count) books, scan \(Int(scanned.timeIntervalSince(start) * 1000)) ms, organise \(Int(Date().timeIntervalSince(scanned) * 1000)) ms")
    for work in c.works {
        print("■ \(work.title)  by \(work.artists.joined(separator: ", "))  aka \(work.otherTitles)")
        for e in work.editions {
            print("   \(e.name) missing [\(Numbers.ranges(e.missing))]: " + e.books.map { b in
                let i = c.infos[b.id]!
                return (i.number.map(Numbers.text) ?? "–") + (i.subtitle.isEmpty ? "" : " “\(i.subtitle)”")
            }.joined(separator: ", "))
        }
    }
    for s in c.suggestions { print("? \(s.a) ~ \(s.b): \(s.reason)") }
    arguments.removeSubrange(i...(i + 1))
}
for path in arguments {
    let url = URL(fileURLWithPath: path)
    do {
        let start = Date()
        let source = try BookOpener.open(url)
        let good = source.sizes.indices.allSatisfy { source.image(at: $0) != nil }
        let cover = BookOpener.cover(of: url, maxPixels: 400) != nil
        print("\(good && cover ? "ok  " : "FAIL") \(url.lastPathComponent): \(source.sizes.count) pages, probe \(Probe.read(url)?.pages ?? -1), \(Int(Date().timeIntervalSince(start) * 1000)) ms")
        if !(good && cover) { failures += 1 }
    } catch { print("error \(url.lastPathComponent): \(error.localizedDescription)") }
}
print(failures == 0 ? "All checks passed" : "\(failures) failed")
exit(failures == 0 ? 0 : 1)
