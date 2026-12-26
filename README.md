# X-Blades (Xbox 360) – Japanese-to-English retranslation

A new English translation of the **Japanese release of X-Blades**, played with its **original Japanese voices**.

### About the Japanese version

X-Blades was released in Japan by **Ubisoft Japan** (Ubisoft KK), with a full Japanese voice cast of its own:

| Character | Japanese voice | English dub |
|---|---|---|
| Ayumi | **Rie Kugimiya** | Morla Gorrondona |
| Jay | **Satoshi Hino** | Doug Boyd |
| The Dark / The Light | **Hisao Egawa** | J.S. Gilbert |

The Japanese voices were recorded at Sound Valley and Omnibus Japan, with Akiko Noguchi directing (recording coordination by eNa Co., Ltd.). Pole to Win Co., Ltd. handled localization QA and testing. All of this is listed in the Japanese disc's own end credits, which you'll see in English with this patch.

### Why a retranslation

The Japanese script often differs from the English dub. Lines are split differently, some say other things, and the boss taunts were never subtitled at all. The English release's subtitles were written for the English dub, so they don't match the Japanese voices. This patch retranslates the spoken dialogue directly from the Japanese, times every line to the Japanese voices and puts the menus, tips and descriptions in English.

| | |
|---|---|
| ![Cutscene with English subtitles](images/cutscene.jpg) | ![Boss taunt with an English subtitle, Large size](images/boss.jpg) |
| ![English tutorial tips](images/tutorial.jpg) | ![Options page with the new V-Sync and Subtitle size settings](images/options.jpg) |

## The translation

- **Cutscenes, retranslated from the Japanese.** Every subtitled line was translated from what the Japanese cast actually says, in natural English. The lines are retimed so each one appears while it's spoken.
- **Boss taunts, subtitled for the first time.** In the Japanese release they had no text at all. Each taunt is translated from its Japanese voice clip, and longer taunts move to their next line as it's spoken. The subtitle box now sits in the middle of the screen.
- **Menus, tips and descriptions in English.** Options, tutorial tips, item and spell descriptions and loading tips use the game's official English text, which the Japanese disc already contains. English fonts are added so it all displays properly.

## Small improvements

- **No camera motion blur** when you turn or move fast. The few story moments that use blur as an effect still have it.
- **New V-Sync setting** in Options (under *blood*):
  - **Yes**: the game as it shipped, with no tearing.
  - **No**: frames appear as soon as they're ready. That's a little smoother when the action gets heavy, but you'll see some tearing.

  The setting takes effect immediately. **Save** keeps it, **Back** undoes it.
- **New Subtitle size setting** in Options (under *V-Sync*): **Normal** (as the game shipped), **Large** (130%) or **Larger** (150%). It applies to cutscene subtitles and boss taunts, from the next cutscene or taunt on. **Save** keeps it.

  ![Cutscene subtitle at Normal and Large size](images/subtitle_sizes.jpg)

Your saves keep working.

One thing stays in Japanese: the small "Now loading" caption on the loading screen. It's a picture, not text.

Tested on a real Xbox 360 (RGH).

## What you need

- **Your own copy of the Japanese X-Blades for Xbox 360**, copied to a folder (a `default.xex` file plus the game's other files). The game isn't included in this download: the patcher changes the files you already have.
- An **RGH/JTAG Xbox 360** that runs games from its hard drive or USB.
- A Windows PC with **Python 3** ([python.org](https://www.python.org/downloads/)). When you install it, tick **"Add python.exe to PATH"**. The first time you run the patcher, it also downloads a small Python add-on (pycryptodome) that it needs to read `default.xex`, so be online for that first run.

## How to install

1. Download `x-blades-japanese-to-english-retranslation-1.2.zip` from the [Releases](../../releases) page and unzip it.
2. Copy the X-Blades game folder from your console to your PC.
3. Drag the game folder onto **`xblades_patch.bat`**.
4. Wait a few seconds until it says **Done**.
5. Copy the game folder back to your console, replacing the old files.

If your dashboard (Aurora, for example) applies a title update to X-Blades, turn it off for this game. A title update would replace the patched `default.xex`.

## Going back to Japanese

Drag the game folder on your PC onto **`undo_patch.bat`**, then copy the folder back to your console. This needs the `.bak` files the patcher made, so keep them if you might want to go back.

## If something goes wrong

- If a file isn't the one the patcher expects (another version of the game, or already changed by another tool), the patcher changes **nothing** and tells you which file.
- The patcher keeps each original next to the new file, ending in `.bak` (for example `default.xex.bak`). The console doesn't need them, but they do no harm there. Keep them on your PC.
- Running the patcher twice is safe: it always starts again from the `.bak` originals.
- Spotted a subtitle that's wrong or doesn't match the voice? Please open an issue and say which scene or boss.

## Credits

- X-Blades © Gaijin Entertainment. Japanese release by Ubisoft Japan. This is an unofficial fan patch, not connected with Gaijin Entertainment, Ubisoft or Microsoft.
- The Japanese performances of Rie Kugimiya, Satoshi Hino and Hisao Egawa are what this retranslation is built on.
- The English text in menus and tips comes from the game itself (the Japanese disc already contains it). The subtitles and boss lines are new translations of the Japanese voice track.

How the patch works, for developers: see [TECHNICAL.md](TECHNICAL.md).

## License

The patcher's own code is free to use and share under the MIT license (see `LICENSE`). A few files in `lib` come under other licenses, listed in [TECHNICAL.md](TECHNICAL.md#licenses). The game isn't included, but two small parts of the download come from it: the cutscene timing files (with new timings) and the letters the English fonts need.
