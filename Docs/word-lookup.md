# Looking up Japanese words with Uyomi

This is an optional part of [Tankō](../README.md), the manga reader for Mac and Windows.

If you use [Uyomi](https://github.com/JosiolaMenace/Uyomi), a free Japanese dictionary tool, Tankō can show what a word
means when you rest the pointer on it, and add it to [Anki](https://apps.ankiweb.net/). This is **off** until you connect
Uyomi in the settings; without it, nothing in Tankō mentions it again.

![A dictionary card beside a word of the page](pictures/mac-words.png)

## Connect Uyomi

1. Install Uyomi **from its source code** ([on a Mac](https://github.com/JosiolaMenace/Uyomi#installing-from-the-source-code-intel-macs),
   [on Windows](https://github.com/JosiolaMenace/Uyomi/blob/main/CONTRIBUTING.md#running-from-source)), and open it once so that it gets its
   dictionaries. The ready-made Uyomi app can't be connected, because Tankō runs Uyomi's own code in the background.
2. In Tankō, open **Settings › Word lookup**, click **Connect…** and choose Uyomi's folder.
3. Open a book in Japanese and rest the pointer on a word. The card behaves as Uyomi’s does: turn the wheel over the word or
   the card for a longer or a shorter word (Ctrl and the wheel still zoom).

A bar says how common the word is: full for the most common words, the ones worth learning first, and nearly empty for
rare ones. In **Word frequency**, in the settings, you can choose its exact **rank** instead (#569 is the 569th most used word), or plain **words** such as *common* or *rare*.
When the rank isn't known, the card shows the nearest thing it knows.

On Windows, **Settings › Word lookup › Uyomi Settings…** says whether Uyomi, its dictionaries and Anki answer, and lets
you choose when the card appears (at rest, or while Shift, Ctrl or Alt is held), after how long, and how many meanings it shows. **Style** picks Tankō's card or Uyomi's own, in the colours and text size set in Uyomi.

**U** turns the lookup on and off, and **A** adds the word to Anki with its sentence. The card uses Uyomi's language,
dictionaries and Anki deck. **Disconnect**, in the same place, removes it all.

![The settings, with word lookup not connected](pictures/mac-settings.png)
