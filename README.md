<p align="center"><img src="Icons/9-Gutters.png" alt="Tankō's icon" width="128"></p>

<h1 align="center">Tankō</h1>

<p align="center">A quiet manga reader for macOS, made for reading in Japanese.</p>

## Features

- **Library**: point it at your folders. Books are grouped by series, artist or subfolder, and the same work is
  recognised under its different names (*Bonne nuit Punpun* and *おやすみプンプン*). Files are never renamed or moved,
  and only the Duplicates window can put one in the Trash, after asking.
- **Search** by series, artist or volume, in Japanese or romaji, with small typos forgiven.
- **Reader**: one page, two pages or long strip, right to left or left to right, margin cropping, bookmarks, a grid of
  all pages, progress kept for each book.
- **Full screen that OCR tools can draw over**: it stays on the current desktop instead of moving to its own Space.
- **Word lookup**: rest the pointer on a Japanese word to see its meaning, and press A to add it to Anki. This uses
  [Uyomi](https://github.com/JosiolaMenace/Uyomi).
- **Text selection** on the page, including vertical Japanese.
- **Formats**: folders of images, CBZ, CBR, CB7, CBT, ZIP, RAR, 7Z, PDF and image-based EPUB.

Press **H** while reading to see every shortcut.

## Build

You need macOS 14 or later and Apple's Command Line Tools (`xcode-select --install`).

```bash
cd Source && ./build.sh
```

This makes `Tanko.app` in the project's main folder. It is signed for your own Mac only, so macOS may ask again for
access to your folders after each build.

## Word lookup

Install Uyomi [from its source code](https://github.com/JosiolaMenace/Uyomi#installing-from-the-source-code-intel-macs)
and open it once so that it downloads its dictionaries, then reopen Tankō. The ready-made Uyomi download is not enough:
Tankō runs Uyomi's Python code in the background. Uyomi's dictionaries, card settings and Anki deck are used as they are.

## Source

| Folder | Contents |
|---|---|
| `Source/Sources/Tanko` | The app: library, reader, word cards |
| `Source/Sources/TankoCore` | Reading files, understanding names, grouping works |
| `Source/Sources/TankoCheck` | Self-checks: `swift run TankoCheck` in `Source` |
| `Source/Resources/uyomi_helper.py` | The link with Uyomi |
| `Source/Tools` | Draws the icons and test pages |
| `Icons` | The icon and the other designs considered |
