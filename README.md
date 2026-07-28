# New Love Plus+ — Simplified Chinese Translation

**English** · [简体中文](README_CN.md)

A Simplified Chinese translation patch for **NEWラブプラス+** (New Love Plus+, Nintendo 3DS,
Title ID `00040000000F4E00`).

This release continues the earlier v2.1.1 Simplified Chinese patch. It keeps that patch's font
and UI foundation, and rebuilds the **text** on top of it: every dialogue script and system
string was re-translated and then proofread line by line across several rounds of tester
feedback.

> **You need your own copy of the game.** This patch contains only modified game files and is
> applied on top of a game you already own.

---

## Contents

- [Requirements](#requirements)
- [Installation (3DS, Luma3DS LayeredFS)](#installation-3ds-luma3ds-layeredfs)
- [Installation (emulator)](#installation-emulator)
- [Verifying it worked](#verifying-it-worked)
- [Uninstalling](#uninstalling)
- [Save data](#save-data)
- [What is translated](#what-is-translated)
- [Known issues](#known-issues)
- [Reporting a problem](#reporting-a-problem)
- [FAQ](#faq)
- [What's new](#whats-new)
- [Credits](#credits)
- [Legal](#legal)
- [Release files and checksums](#release-files-and-checksums)

---

## Requirements

|             |                                                              |
| ----------- | ------------------------------------------------------------ |
| **Game**    | NEWラブプラス+ — **Japanese** region, Title ID `00040000000F4E00` (cartridge or installed digital copy) |
| **Console** | A 3DS family system with custom firmware — **Luma3DS 8.0 or newer** |
| **Setting** | Luma3DS configuration → **"Enable game patching"** must be ON |
| **SD card** | ~700 MB free                                                 |

The patch targets the Japanese release only. It will not apply to any other region or to the
original *Love Plus+* / *New Love Plus* titles, which use different title IDs.

---

## Installation (3DS, Luma3DS LayeredFS)

1. Power off the console and put the SD card in your PC.

2. Download `NLPP_CHN_2.2.1_Release_LayeredFS.zip` from the
   [Releases](https://github.com/YuriYuriLove/NLPPCHN/releases) page and extract it.

3. Copy the extracted `00040000000F4E00` folder into `luma/titles/` on the SD card, so the
   result looks like this:

   ```
   sd:/luma/titles/00040000000F4E00/romfs/img.bin
   sd:/luma/titles/00040000000F4E00/romfs/SystemData/TextResource/textresource_jpn.trb
   sd:/luma/titles/00040000000F4E00/romfs/SystemData/TextResource/textresource_config.trb
   sd:/luma/titles/00040000000F4E00/romfs/script/bin/script/*.dbin2
   ```

   If a `luma/titles/00040000000F4E00` folder already exists from a previous version, **delete
   it first**, then copy the new one in. Merging over an old install can leave stale files
   behind.

4. Put the SD card back, hold **SELECT** during boot to open the Luma3DS configuration menu,
   and make sure **"Enable game patching"** is enabled. Press START to save.

5. Launch the game. It should now be in Chinese.

`README.txt` inside the ZIP is the Chinese-language copy of these instructions and the
changelog; it is included for convenience and can be deleted after installation.

---

## Installation (emulator)

The patch also works under 3DS emulators that support LayeredFS-style mods. In Azahar or
Citra-derived builds, place the same `00040000000F4E00` folder inside the emulator's mods
directory:

```
<emulator user directory>/load/mods/00040000000F4E00/romfs/...
```

Then make sure mod loading / "custom textures & patches" is enabled for the title. Exact menu
names differ between builds — check your emulator's documentation if the game still boots in
Japanese.

---

## Verifying it worked

The quickest check: the **title screen** shows a Chinese version banner reading `V2.2.1`.
If the title screen is still entirely Japanese, the patch is not being loaded — see the FAQ.

---

## Uninstalling

Delete `sd:/luma/titles/00040000000F4E00/` (or the emulator's mod folder). The game files
themselves are never modified, so removing the folder restores the original Japanese game
completely.

---

## Save data

- **Save files are not touched by this patch.** Saves made with the Japanese game, with v2.1.1,
  or with any 2.2 beta all continue to work, and you can switch the patch on and off freely.
- Names you have already entered (your own name, nicknames you taught the girlfriend) are stored
  in your save as you typed them and are **not** re-translated.
- **As always, back up your save before installing anything.**

---

## What is translated

| Area                                                         | Status                                                       |
| ------------------------------------------------------------ | ------------------------------------------------------------ |
| Main story dialogue — all routes (Manaka / Rinko / Nene) and the common route | Translated and proofread                       |
| System text, menus, item and food descriptions, news and event listings | Translated                                                   |
| Phone mail — greetings, wake-up, goodnight, in-class templates and keyword dictionary | Translated                                                   |
| Nickname and voice-recognition lists                         | Translated                                                   |
| Minigames, quizzes, staff roll                               | Translated                                                   |
| Most of the UI images — travel mode, name stamps, room icons, data transfer, title screen | Translated                                                   |

---

## Known issues

- **Substituted glyphs.** The in-game font is inherited from the original release and extended
  for Chinese. A small number of rare characters have no glyph of their own in that font and are
  displayed using a visually similar character instead. Most substitutions are traditional or
  variant forms and are hard to notice. The one currently known to be clearly visible is **弈**,
  which renders as its upper component **亦** — so `博弈` appears on screen as `博亦`. This is a
  *display* issue only: the underlying text is correct, and search, saves and story
  comprehension are unaffected. If you spot another character that renders as the wrong glyph,
  please report it; the missing glyphs will be filled in in a later version.
- **Option overflow in the English exam minigame.** Answer choices are shown bilingually
  (Japanese with the Chinese meaning in brackets), and a few of the longer ones can overrun the
  answer box. Reports of specific cases are welcome so the wording can be shortened.

---

## Reporting a problem

Please **[search the existing issues](https://github.com/YuriYuriLove/NLPPCHN/issues?q=is%3Aissue)**
first, including closed ones — if your problem is already reported, adding a screenshot to that
thread is more useful than a new one. Otherwise, open
[a new issue](https://github.com/YuriYuriLove/NLPPCHN/issues/new/choose). Two templates are
provided:

- **Translation issue** — a mistranslation, a wrong name or honorific, an inconsistent term, a
  typo, or text that is still in Japanese.
- **Bug report** — a crash or freeze, garbled or misaligned text, text running out of its box,
  an untranslated or broken image, or anything that behaves differently from the unpatched game.

What makes a report easy to act on:

1. **A photo or screenshot.** This is by far the most useful thing you can attach — it pins down
   the exact string.
2. **Where it happened**: which girlfriend's route, roughly which point in the story, and which
   screen or menu.
3. **What is wrong and what you would expect instead.** If you can read the Japanese original,
   including it is a big help, but it is not required.
4. **The patch version** (see the title screen) and whether you are on a console or an emulator.

Please report one issue per report where you can — a list of twenty items in a single thread is
much harder to track to completion than twenty small ones.

---

## FAQ

**The game still boots in Japanese.**
Check, in order: "Enable game patching" is enabled in the Luma3DS config menu; the folder is at
`luma/titles/00040000000F4E00/romfs/...` and not nested one level too deep (a common mistake is
`luma/titles/00040000000F4E00/00040000000F4E00/romfs`); you are running the **Japanese** copy of
*New Love Plus+*; and your Luma3DS is version 8.0 or newer.

**Do I need to uninstall v2.1.1 or an earlier 2.2 beta first?**
Delete the old `00040000000F4E00` folder, then copy the new one in. Do not merge.

**Is my save from the Japanese game / v2.1.1 compatible?**
Yes. See [Save data](#save-data).

**Does this work on the original *Love Plus+* or *New Love Plus*?**
No. This targets `00040000000F4E00` only.

**Can I include this in a repack or pre-patched ROM?**
Please don't distribute the game itself. Linking to this release is fine.

---

## What's new

v2.2.1 is the finished release of the 2.2 line: a complete re-translation of every dialogue
script and system string on top of v2.1.1, followed by several rounds of tester feedback and
correction.

- **Summary of the changes** — see the [latest release notes](https://github.com/YuriYuriLove/NLPPCHN/releases/latest).
- **Full itemized changelog** — ships inside the ZIP as `README.txt` (Chinese).

---

## Credits

- The team behind the original Simplified Chinese v2.1 / v2.1.1 patch, whose font work, UI
  translation and tooling this release builds directly on.
- Everyone who played through a beta and sent in reports — the great majority of the fixes
  listed above started as a tester's screenshot.
- KONAMI, for the game.
- [gdkchan/NLPTextTool](https://github.com/gdkchan/NLPTextTool)
- [gdkchan/NLPUnpacker](https://github.com/gdkchan/NLPUnpacker)

---

## Legal

This is a free, non-commercial fan translation, made by fans for fans, with no affiliation to or
endorsement from KONAMI. *New Love Plus+* and all related characters, artwork and trademarks are
the property of their respective owners.

This repository distributes **only** modified game data files, intended to be applied on top of
a legally obtained copy of the game. It does not contain the game, and it is not a substitute
for buying it. Do not sell this patch, bundle it with a copy of the game, or use it in any
commercial way.

If you are a rights holder and want this taken down, please open an issue and it will be
removed.

---

## Release files and checksums

| File                                   | Size                       |           |
| -------------------------------------- | -------------------------- | --------- |
| `NLPP_CHN_2.2.1_Release_LayeredFS.zip` | 650,363,416 bytes (621 MB) | 581 files |

```
MD5     606ebd0d689dd303cf419a03e3d75701
SHA256  800b9cf2326f95e30410725dd3b8508dd00f8894c78b54e9166642b29370097a
```

Contents: `img.bin` (fonts and UI images), `textresource_jpn.trb` and `textresource_config.trb`
(system text), 577 `.dbin2` dialogue scripts, and a Chinese `README.txt`.
