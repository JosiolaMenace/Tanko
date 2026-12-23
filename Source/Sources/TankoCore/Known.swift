import Foundation

/// Well-known works whose titles differ between languages in ways no spelling comparison can catch.
/// Works offline; anything not listed can still be combined by hand in the library.
public struct KnownWork: Sendable {
    public let titles: [String]
    public let artists: [String]
}

public enum Known {
    public static let works: [KnownWork] = """
    Attack on Titan|L'Attaque des Titans|進撃の巨人|Shingeki no Kyojin = Hajime Isayama
    One Piece|ワンピース = Eiichiro Oda
    Naruto|ナルト|NARUTO -ナルト- = Masashi Kishimoto
    Bleach|ブリーチ = Tite Kubo
    Dragon Ball|ドラゴンボール = Akira Toriyama
    Dr. Slump|Dr.スランプ|ドクタースランプ = Akira Toriyama
    Berserk|ベルセルク = Kentaro Miura
    Akira|アキラ = Katsuhiro Otomo
    Domu|童夢|Dômu Rêves d'enfants|Domu A Child's Dream = Katsuhiro Otomo
    Yotsuba&!|Yotsuba|Yotsubato|よつばと! = Kiyohiko Azuma
    Azumanga Daioh|あずまんが大王 = Kiyohiko Azuma
    Goodnight Punpun|Bonne nuit Punpun|おやすみプンプン|Oyasumi Punpun = Inio Asano
    Solanin|ソラニン = Inio Asano
    Dead Dead Demon's Dededede Destruction|Dead Dead Demon's|デッドデッドデーモンズデデデデデストラクション = Inio Asano
    A Girl on the Shore|La Fille de la plage|うみべの女の子 = Inio Asano
    Great Teacher Onizuka|GTO = Toru Fujisawa
    A Journal of My Father|Le Journal de mon père|父の暦|Chichi no Koyomi = Jiro Taniguchi
    A Distant Neighborhood|Quartier lointain|遥かな町へ = Jiro Taniguchi
    The Walking Man|L'Homme qui marche|歩くひと|歩く人 = Jiro Taniguchi
    The Summit of the Gods|Le Sommet des dieux|神々の山嶺 = Jiro Taniguchi, Baku Yumemakura
    The Solitary Gourmet|Le Gourmet solitaire|孤独のグルメ = Jiro Taniguchi, Masayuki Kusumi
    Fullmetal Alchemist|鋼の錬金術師|Hagane no Renkinjutsushi = Hiromu Arakawa
    Silver Spoon|銀の匙|銀の匙 Silver Spoon = Hiromu Arakawa
    Death Note|デスノート = Takeshi Obata, Tsugumi Ohba
    Bakuman|バクマン。 = Takeshi Obata, Tsugumi Ohba
    Hikaru no Go|ヒカルの碁 = Takeshi Obata, Yumi Hotta
    Monster|モンスター = Naoki Urasawa
    20th Century Boys|20世紀少年 = Naoki Urasawa
    Pluto|プルートウ = Naoki Urasawa
    Master Keaton|MASTERキートン = Naoki Urasawa
    Vagabond|バガボンド = Takehiko Inoue
    Slam Dunk|スラムダンク = Takehiko Inoue
    Real|リアル = Takehiko Inoue
    Vinland Saga|ヴィンランド・サガ = Makoto Yukimura
    Planetes|プラネテス = Makoto Yukimura
    Hunter x Hunter|Hunter×Hunter|ハンター×ハンター = Yoshihiro Togashi
    Yu Yu Hakusho|幽☆遊☆白書|幽遊白書 = Yoshihiro Togashi
    JoJo's Bizarre Adventure|ジョジョの奇妙な冒険|Jojo no Kimyou na Bouken = Hirohiko Araki
    Demon Slayer|Kimetsu no Yaiba|Demon Slayer Kimetsu no Yaiba|鬼滅の刃 = Koyoharu Gotouge
    Jujutsu Kaisen|呪術廻戦 = Gege Akutami
    Chainsaw Man|チェンソーマン = Tatsuki Fujimoto
    Fire Punch|ファイアパンチ = Tatsuki Fujimoto
    Look Back|ルックバック = Tatsuki Fujimoto
    My Hero Academia|僕のヒーローアカデミア|Boku no Hero Academia = Kohei Horikoshi
    Tokyo Ghoul|東京喰種|東京喰種トーキョーグール = Sui Ishida
    The Promised Neverland|約束のネバーランド|Yakusoku no Neverland = Posuka Demizu, Kaiu Shirai
    Spy x Family|Spy×Family|スパイファミリー = Tatsuya Endo
    Frieren|Frieren Beyond Journey's End|葬送のフリーレン|Sousou no Frieren = Tsukasa Abe, Kanehito Yamada
    Dungeon Meshi|Delicious in Dungeon|Gloutons et Dragons|ダンジョン飯 = Ryoko Kui
    Witch Hat Atelier|L'Atelier des sorciers|とんがり帽子のアトリエ = Kamome Shirahama
    The Apothecary Diaries|Les Carnets de l'apothicaire|薬屋のひとりごと = Nekokurage, Natsu Hyuga
    Blue Period|ブルーピリオド = Tsubasa Yamaguchi
    Land of the Lustrous|L'Ère des cristaux|宝石の国|Houseki no Kuni = Haruko Ichikawa
    Golden Kamuy|ゴールデンカムイ = Satoru Noda
    Kingdom|キングダム = Yasuhisa Hara
    Gantz|ガンツ = Hiroya Oku
    Blame!|ブラム! = Tsutomu Nihei
    Knights of Sidonia|シドニアの騎士 = Tsutomu Nihei
    Uzumaki|Spirale|うずまき = Junji Ito
    Tomie|富江 = Junji Ito
    Parasyte|Parasite|寄生獣|Kiseijuu = Hitoshi Iwaaki
    Historie|ヒストリエ = Hitoshi Iwaaki
    Nausicaä of the Valley of the Wind|Nausicaä|Nausicaä de la vallée du vent|風の谷のナウシカ = Hayao Miyazaki
    Ghost in the Shell|The Ghost in the Shell|攻殻機動隊 = Masamune Shirow
    Lone Wolf and Cub|子連れ狼 = Goseki Kojima, Kazuo Koike
    Buddha|La Vie de Bouddha|ブッダ = Osamu Tezuka
    Black Jack|ブラック・ジャック = Osamu Tezuka
    Phoenix|Phénix|火の鳥|Hi no Tori = Osamu Tezuka
    Astro Boy|鉄腕アトム = Osamu Tezuka
    City Hunter|Nicky Larson|シティーハンター = Tsukasa Hojo
    Fist of the North Star|Hokuto no Ken|Ken le survivant|北斗の拳 = Tetsuo Hara, Buronson
    Saint Seiya|Les Chevaliers du Zodiaque|聖闘士星矢 = Masami Kurumada
    Captain Tsubasa|Olive et Tom|キャプテン翼 = Yoichi Takahashi
    Ranma 1/2|Ranma ½|らんま1/2 = Rumiko Takahashi
    Maison Ikkoku|Juliette je t'aime|めぞん一刻 = Rumiko Takahashi
    Inuyasha|犬夜叉 = Rumiko Takahashi
    Urusei Yatsura|Lamu|うる星やつら = Rumiko Takahashi
    Sailor Moon|Pretty Guardian Sailor Moon|美少女戦士セーラームーン = Naoko Takeuchi
    Cardcaptor Sakura|Card Captor Sakura|カードキャプターさくら = CLAMP
    Nana|ナナ = Ai Yazawa
    Fruits Basket|フルーツバスケット = Natsuki Takaya
    Fairy Tail|フェアリーテイル = Hiro Mashima
    Rurouni Kenshin|Kenshin le vagabond|るろうに剣心 = Nobuhiro Watsuki
    Assassination Classroom|暗殺教室|Ansatsu Kyoushitsu = Yusei Matsui
    Haikyu!!|Haikyuu|ハイキュー!! = Haruichi Furudate
    Blue Lock|ブルーロック = Yusuke Nomura, Muneyuki Kaneshiro
    Detective Conan|Case Closed|Détective Conan|名探偵コナン = Gosho Aoyama
    Food Wars|Shokugeki no Soma|食戟のソーマ = Shun Saeki, Yuto Tsukuda
    Sakamoto Days|サカモトデイズ = Yuto Suzuki
    Dandadan|ダンダダン = Yukinobu Tatsu
    Oshi no Ko|推しの子|【推しの子】 = Mengo Yokoyari, Aka Akasaka
    Kaguya-sama Love Is War|かぐや様は告らせたい = Aka Akasaka
    A Silent Voice|Koe no Katachi|聲の形 = Yoshitoki Oima
    To Your Eternity|不滅のあなたへ = Yoshitoki Oima
    March Comes in Like a Lion|3月のライオン = Chica Umino
    Honey and Clover|ハチミツとクローバー = Chica Umino
    The Seven Deadly Sins|Seven Deadly Sins|七つの大罪|Nanatsu no Taizai = Nakaba Suzuki
    Doraemon|ドラえもん = Fujiko F. Fujio
    Crayon Shin-chan|Shin-chan|クレヨンしんちゃん = Yoshito Usui
    Chi's Sweet Home|Chi Une vie de chat|チーズスイートホーム = Kanata Konami
    Bride Stories|A Bride's Story|乙嫁語り = Kaoru Mori
    Mushishi|蟲師 = Yuki Urushibara
    Eyeshield 21|アイシールド21 = Yusuke Murata, Riichiro Inagaki
    One Punch Man|One-Punch Man|ワンパンマン = Yusuke Murata, ONE
    Mob Psycho 100|モブサイコ100 = ONE
    Dr. Stone|ドクターストーン = Boichi, Riichiro Inagaki
    """.split(separator: "\n").map { line in
        let halves = line.components(separatedBy: " = ")
        return KnownWork(titles: halves[0].components(separatedBy: "|").map { $0.trimmingCharacters(in: .whitespaces) },
                         artists: halves[1].components(separatedBy: ", "))
    }

    /// The same names as printed in Japanese, so either script finds the other.
    public static let nativeArtists: [String: String] = [
        "Hajime Isayama": "諫山創", "Eiichiro Oda": "尾田栄一郎", "Masashi Kishimoto": "岸本斉史", "Tite Kubo": "久保帯人",
        "Akira Toriyama": "鳥山明", "Kentaro Miura": "三浦建太郎", "Katsuhiro Otomo": "大友克洋", "Kiyohiko Azuma": "あずまきよひこ",
        "Inio Asano": "浅野いにお", "Toru Fujisawa": "藤沢とおる", "Jiro Taniguchi": "谷口ジロー", "Hiromu Arakawa": "荒川弘",
        "Takeshi Obata": "小畑健", "Tsugumi Ohba": "大場つぐみ", "Naoki Urasawa": "浦沢直樹", "Takehiko Inoue": "井上雄彦",
        "Makoto Yukimura": "幸村誠", "Yoshihiro Togashi": "冨樫義博", "Hirohiko Araki": "荒木飛呂彦", "Koyoharu Gotouge": "吾峠呼世晴",
        "Gege Akutami": "芥見下々", "Tatsuki Fujimoto": "藤本タツキ", "Kohei Horikoshi": "堀越耕平", "Sui Ishida": "石田スイ",
        "Tatsuya Endo": "遠藤達哉", "Ryoko Kui": "九井諒子", "Kamome Shirahama": "白浜鴎", "Tsubasa Yamaguchi": "山口つばさ",
        "Haruko Ichikawa": "市川春子", "Satoru Noda": "野田サトル", "Yasuhisa Hara": "原泰久", "Hiroya Oku": "奥浩哉",
        "Tsutomu Nihei": "弐瓶勉", "Junji Ito": "伊藤潤二", "Hitoshi Iwaaki": "岩明均", "Hayao Miyazaki": "宮崎駿",
        "Masamune Shirow": "士郎正宗", "Osamu Tezuka": "手塚治虫", "Tsukasa Hojo": "北条司", "Tetsuo Hara": "原哲夫",
        "Masami Kurumada": "車田正美", "Rumiko Takahashi": "高橋留美子", "Naoko Takeuchi": "武内直子", "Ai Yazawa": "矢沢あい",
        "Hiro Mashima": "真島ヒロ", "Gosho Aoyama": "青山剛昌", "Yoshitoki Oima": "大今良時", "Chica Umino": "羽海野チカ",
        "Kaoru Mori": "森薫", "Yuki Urushibara": "漆原友紀", "Yusuke Murata": "村田雄介",
    ]

    private static let byKey: [String: Int] = {
        var table: [String: Int] = [:]
        for (i, work) in works.enumerated() { for t in work.titles { table[Names.key(t)] = i } }
        return table
    }()

    static func index(ofKey key: String) -> Int? { byKey[key] }

    /// Every artist this app knows, one spelling each.
    static let artists: [String] = {
        var seen = Set<String>()
        return works.flatMap(\.artists).filter { seen.insert($0).inserted }
    }()

    /// Canonical spelling for a *full* name; nil for unknown names and ambiguous bare surnames.
    public static func artist(named name: String) -> String? {
        if let hit = nativeArtists.first(where: { $0.value == name.filter { !$0.isWhitespace } }) { return hit.key }
        guard Names.words(name).count > 1 else { return artists.first { $0.lowercased() == name.lowercased() } }
        return artists.first { Names.samePerson($0, name) }
    }
}
