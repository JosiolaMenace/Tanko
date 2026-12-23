<p align="center"><img src="Icons/9-Gutters.png" alt="" width="112"></p>

<h1 align="center">Tankō</h1>

<p align="center">A quiet manga reader for Mac and Windows.<br>Point it at your folders: it sorts out the series, the artists and where you stopped.</p>

<p align="center">
  <a href="https://github.com/JosiolaMenace/Tanko/releases/latest"><b>Download</b></a> ·
  <a href="#install">Install</a> ·
  <a href="#the-library">Library</a> ·
  <a href="#the-reader">Reader</a> ·
  <a href="#shortcuts">Shortcuts</a> ·
  <a href="#common-questions">Questions</a> ·
  <a href="#build-it-yourself">Build</a>
</p>

![The library, with the book being read at the top and every series below](Docs/pictures/mac-library.png)

- **Your files stay as they are.** Tankō reads the folders and files you already have. It never renames or moves them.
- **It understands names.** `Berserk T01`, `Berserk v02` and `ベルセルク 第03巻` end up in one series.
- **It reads almost anything**: folders of images, CBZ, CBR, CB7, CBT, ZIP, RAR, 7Z, PDF, and EPUB made of images.
- **It stays out of the way.** The controls appear only when you go to the edge of the page, and the full screen lets
  text recognition (OCR) tools draw over it.
- **It is private.** No account, no tracking, nothing sent anywhere. Tankō itself never goes online.

The books in these pictures were drawn for this page. Tankō comes without any manga.

## Install

Get the file for your computer from the [latest release](https://github.com/JosiolaMenace/Tanko/releases/latest).

| Computer | File | Needs |
|---|---|---|
| Mac | `Tanko-…-macOS.dmg` | macOS 14 Sonoma or later, Apple silicon or Intel |
| Windows | `Tanko-…-windows-setup.exe` | Windows 10 (version 1809) or 11, 64-bit |
| Windows, without installing | `Tanko-…-windows-portable.zip` | The same. Unzip it, then open `Tanko.exe` |

Tankō is free and isn't signed with a paid developer certificate, so your computer warns you the first time.

**On a Mac**

1. Open the `.dmg` and drag Tankō to Applications.
2. Open Tankō. macOS says it can't check it: click **Done**.
3. Go to **System Settings › Privacy & Security**, scroll down and click **Open Anyway**. This is needed once.

**On Windows**

1. Open the `setup.exe`. If a blue SmartScreen window appears, click **More info**, then **Run anyway**.
2. Follow the installer. It needs no administrator rights, and Tankō is then in the Start menu.

`SHA256SUMS.txt`, in each release, lets you check that a download is intact.

## First steps

1. Click **Add** and choose the folder that holds your manga, or drop it on the window. Subfolders are included.
2. Click a series, then a volume.
3. Turn the pages with the arrow keys, a swipe, the mouse wheel, or a click near the left or right edge.
4. Press **H** to see every shortcut.

Next time, the panel at the top of the library takes you back to your page. New files in your folders appear by
themselves.

## The library

### Series, artists, folders

Three tabs show the same books in three ways: every **series**, grouped by **artist**, or by **folder**, the way you
arranged them on your disk. You can also filter (unread, reading, finished, favourites) and sort.

![The library grouped by artist](Docs/pictures/mac-artists.png)

### One page for each work

A series page shows its volumes, what you have read, the volumes you are **missing**, and the artist's other works.
Finished books carry a small red 読了 seal, "finished reading".

![A series page saying that volume 4 is missing](Docs/pictures/mac-series.png)

When you own a work in several languages, it stays one work with a tab for each language. Tankō recognises more than a
hundred well-known works under their Japanese, English and French titles: *Bonne nuit Punpun*, *Goodnight Punpun* and
*おやすみプンプン* are the same.

![One series with a French and a Japanese edition](Docs/pictures/mac-editions.png)

### How names are read

There is nothing to fill in. Tankō looks at the file name, its folders, and the `ComicInfo.xml` that many manga tools
add. All of these work:

| Name | What Tankō understands |
|---|---|
| `Paper Harbour v03 (Ren Asagiri) (2021) [EN].cbz` | Volume 3, by Ren Asagiri, 2021, in English |
| `[月見はな] 終電のねこ 第03巻.zip` | Volume 3 of 終電のねこ, by 月見はな, in Japanese |
| `Kumori/T02.cbr` | Volume 2 of Kumori |
| `Lanterns c012.cbz` | Chapter 12 of Lanterns |

Small differences in spelling, accents and capitals don't matter, nor whether an artist's surname comes first.

If a guess is wrong, the pencil on the series page corrects the title, the artists and the language, and the **…** menu
combines or separates series. When Tankō isn't sure that two series are the same, it asks. Your answers are remembered,
and always win.

### Duplicates and statistics

The **…** menu holds two more windows. **Duplicates** lists the volumes you have more than once, so you can remove the
spare. **Reading Statistics** shows the volumes and pages you read, the time spent, and your last 30 days, counted on
this computer only.

### Search

Search by series, artist or volume, in Japanese or in romaji: `asagiri`, `punpun 3`, `shuuden`. Small typos are
forgiven.

## The reader

![Two pages open in the reader](Docs/pictures/mac-reader.png)

- **One page, two pages or a long strip** for webtoons, which Tankō recognises by their tall pages.
- **Right to left or left to right.** Manga starts right to left. Folders named *BD* or *Comics* start left to right.
- **Two pages that line up.** Wide drawings stand alone. If the pairs are off by one, press **S**.
- **Crop margins** (**C**) and **fit width** (**W**) for small screens.
- **Bookmarks**, a **grid of all pages**, and the next volume offered at the end of each one.
- **Page turns you mean.** With a touchpad, the page turns on a clear swipe, once for each swipe, and not on a slight
  brush. Going back lands where you left the previous page, at the zoom you have now.
- **No surprise.** While you swipe, a small tab comes out of the side the next page is on and fills with red. Once it is
  full, lift your fingers and the page turns; move back a little first, and it stays. Pages then slide gently into
  place. **Settings › Page turns** offers *Slide*, *Fade* or *None*.

These choices are remembered for each series.

Move the pointer to the top or bottom edge, or click the middle of the page, to show the controls.

| Controls | All pages |
|---|---|
| ![The reader's controls](Docs/pictures/mac-controls.png) | ![The grid of all pages](Docs/pictures/mac-pages.png) |

### Reading in Japanese with an OCR tool

Press **F** for full screen. Tankō uses an ordinary window without a border, on the desktop you are on, so tools that
capture the screen or draw over it keep working. The controls stay away from the drawings, and pages are drawn sharply at
the size you see. You can also copy the page as an image (**⌘C** on a Mac, **Ctrl+C** on Windows).

### Copying the text

Press **L**, then drag over the text to select it, vertical Japanese included, and copy it. A double click takes a whole
bubble on Windows. **⇧⌘C** on a Mac, or **Ctrl+Shift+C** on Windows, copies all the text of the page at once. The text is
read on your computer:

- **On a Mac**, by macOS itself.
- **On Windows 11**, by the Snipping Tool that comes with Windows. If it is missing, install it from the Microsoft Store.
  The first time takes a few seconds: Tankō keeps its own copy of the files it needs.
- **On Windows 10**, by Windows' built-in recognition, for the languages you add in **Settings › Time & Language ›
  Language** with their *optical character recognition*. It is less accurate, and poor with vertical text.

## Optional: look up words

If you use [Uyomi](https://github.com/JosiolaMenace/Uyomi), a free Japanese dictionary tool, Tankō can show what a word
means when you rest the pointer on it, and add it to [Anki](https://apps.ankiweb.net/). This is **off** until you connect
Uyomi in the settings; without it, nothing in Tankō mentions it again.

![A dictionary card beside a word of the page](Docs/pictures/mac-words.png)

1. Install Uyomi **from its source code** ([on a Mac](https://github.com/JosiolaMenace/Uyomi#installing-from-the-source-code-intel-macs),
   [on Windows](https://github.com/JosiolaMenace/Uyomi/blob/main/CONTRIBUTING.md#running-from-source)), and open it once so that it gets its
   dictionaries. The ready-made Uyomi app can't be connected, because Tankō runs Uyomi's own code in the background.
2. In Tankō, open **Settings › Word lookup**, click **Connect…** and choose Uyomi's folder.
3. Open a book in Japanese and rest the pointer on a word.

**U** turns the lookup on and off, and **A** adds the word to Anki with its sentence. The card uses Uyomi's language,
dictionaries and Anki deck. **Disconnect**, in the same place, removes it all.

![The settings, with word lookup not connected](Docs/pictures/mac-settings.png)

## Shortcuts

| Key | Action |
|---|---|
| **← →** | Turn the page, in the direction the book reads |
| **Space**, **Shift+Space** | Move down the page then turn it, or go back |
| **↑ ↓** | Move up or down the page |
| Click near an edge | Turn the page |
| Click the middle | Show or hide the controls |
| **F** | Full screen |
| **D** | One or two pages |
| **V** | Long strip |
| **R** | Reading direction |
| **W** | Fit width |
| **C** | Crop margins |
| **S** | Shift the page pairs by one |
| **+**, **−**, **Z** | Zoom in, zoom out, reset |
| **T** | All pages |
| **G** | Go to a page |
| **B** | Bookmark |
| **N**, **P** | Next or previous volume |
| **H** | All shortcuts |
| **Esc** | Close what is open, leave full screen, then go back to the library |
| **⌘C** / **Ctrl+C** | Copy the selected text, or else the page as an image |
| **L** | Select text on the page |
| **⇧⌘C** / **Ctrl+Shift+C** | Copy all the text of the page |
| **U**, **A** | With Uyomi connected: word lookup on or off, add the word to Anki |

## Mac and Windows

Both read the same formats, recognise names in the same way and follow the light or dark theme of your computer.

| | Mac | Windows |
|---|---|---|
| Library, series pages, search, corrections | Yes | Yes |
| Reader, full screen for OCR tools, bookmarks | Yes | Yes |
| Optional word lookup with Uyomi | Yes | Yes, still new: please report problems |
| Selecting and copying text on the page | Yes | Yes, best on Windows 11 |
| Duplicates and reading statistics | Yes | Yes |
| HEIC and JPEG XL images | Yes | Yes |

| Mac, dark | Windows |
|---|---|
| ![The library on a Mac in dark mode](Docs/pictures/mac-dark.png) | ![The library on Windows](Docs/pictures/windows-library-light.png) |

## Common questions

**Where is my progress kept?**
On a Mac, in `~/Library/Application Support/Tanko`. On Windows, in `%APPDATA%\Tanko`. A copy is made each day and kept for
a week, in the `Backups` folder there. **Settings › Show Library Data** opens it. Nothing is written beside your books.

**I moved my manga. Is my progress lost?**
No. If a folder can't be found, Tankō says so, and **Locate…** lets you show where it is now. Files moved inside your
folders are recognised by their name.

**Can Tankō delete my files?**
Only in the Duplicates window (in the **…** menu), and only to the Trash or Recycle Bin, after asking you. It never
removes the last copy of a volume.

**An EPUB doesn't open.**
Tankō reads EPUBs made of images, as manga usually are, not novels. Files with copy protection (DRM) or a password can't be
opened either.

**Where can I get manga?**
Tankō doesn't provide any, nor links to any. It opens files you already have.

**How do I uninstall it?**
On a Mac, move Tankō to the Trash. On Windows, use **Settings › Apps**. Your progress stays in the folder above, which you
can delete too.

Something else? [Open an issue](https://github.com/JosiolaMenace/Tanko/issues). An example of a file name helps when a
series is not recognised; please don't attach the manga itself.

## Build it yourself

### Mac

You need Apple's Command Line Tools (`xcode-select --install`).

```bash
cd Source && ./build.sh
```

This makes `Tanko.app` in the project's main folder. `UNIVERSAL=1 DMG=1 ./build.sh` makes the disk image of the releases,
for Apple silicon and Intel. `swift run TankoCheck`, in `Source`, runs the checks.

### Windows

You need [Python](https://www.python.org/downloads/) 3.13.

```bash
cd Windows
pip install -r requirements-dev.txt
python -m tanko
```

`python -m pytest tests` runs the tests (set `PYTHONPATH` to `.` first), and `packaging\build.ps1` makes the app, the
portable zip and, with [Inno Setup](https://jrsoftware.org/isinfo.php), the installer.

### What is where

| Folder | Contents |
|---|---|
| `Source/Sources/Tanko` | Mac app, in Swift: library, reader, word cards |
| `Source/Sources/TankoCore` | Mac: reading files, understanding names, grouping works |
| `Source/Sources/TankoCheck` | Mac: the checks |
| `Source/Resources/uyomi_helper.py` | The optional link with Uyomi, shared by both versions |
| `Source/Tools`, `Icons` | Draws the icon, and the other designs considered |
| `Windows/tanko` | Windows app, in Python with Qt |
| `Windows/tests`, `Windows/packaging` | Windows: tests and installer |
| `Docs` | This page's pictures, and the script that drew their books |

GitHub tests every change on both systems. A tag such as `v2.4.0` prepares a release.

## Licence

Tankō is free software under the [GNU General Public License v3.0 or later](LICENSE), © 2026 JosiolaMenace: you may use it,
study it, change it and share it, as long as what you share stays under the same licence. It comes without any warranty.

The components inside the Windows version are listed in [THIRD_PARTY.md](THIRD_PARTY.md).
