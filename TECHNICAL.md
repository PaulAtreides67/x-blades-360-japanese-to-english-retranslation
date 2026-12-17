# Technical notes

For players, everything you need is in the [README](README.md).

## What the patcher writes

| File | How it is made |
|---|---|
| `ob.vromfs.bin` | Unpacked (VRFSX360 header + zlib), edited, repacked: see below. `lib/vromfs_patch.py` |
| `default.xex` | Decrypted and unpacked (AES + LZX), V-Sync and subtitle size code added, rebuilt unencrypted with basic compression and a fresh page hash chain. `lib/xex_patch.py` |
| `gui/fonts.{720,960,1080}.bin` | VCDIFF patches from the Japanese fonts to the English release's fonts (the Japanese fonts only hold the Latin glyphs their own text needs), then two scaled copies of `system` added: `subtitle_l` (x1.3) and `subtitle_xl` (x1.5). Same glyph images and texture coordinates, pixel boxes, advances and line metrics scaled, inserted before the shared texture entry. `lib/vcdiff.py`, `data/fonts/`, `lib/fonts_big.py` |

Every result is checked against the build that was tested on hardware (SHA-1 in `xblades_patch.py`). `ob.vromfs.bin`
is also accepted when only its zlib stream differs (another zlib version), as long as the unpacked contents match.

## ob.vromfs.bin edits

- Every `lang\*.csv`: the `<Japanese>` field of each row becomes the row's `<English|standard>` field (the Japanese
  disc ships the full English column). Byte-exact field scanner, re-checked with Python's csv module.
- `lang\subtitles.csv` and `lang\voice.csv`: the `<Japanese>` field of 124 cutscene and 190 boss-taunt keys is replaced
  by a translation of the Japanese voice line (`data/subs_en_from_jp.tsv`, `data/voice_en_from_jp.tsv`).
- `video\*.sub.blk` (11 cutscenes): replaced by `data/retimed/`, timings fitted to the Japanese voice track.
- `scripts\gui\hud\hud_dialog.gui`: the Japanese voice clips carry no FMOD sync points, so multi-part taunts never moved
  past part 1. A timer table (`data/banter_sync.tsv`) appends `S` to the key at each part's start time. The box is
  centred and widened (`PW(90)` wide at `PW(5)`); when a taunt starts, `baseFont` of the text nodes is set from
  `settings.subsize` (`system`, `subtitle_l`, `subtitle_xl`).
- `gui\fonts.blk`: `subtitle`, `system_eng` -> `system`, `script_reg_small_digits` -> `script_reg_small` (names that
  only exist in the Japanese font files).
- `scripts\levels\common.nut`: `set_default_motion_blur()` sets the speed factors to zero (the curse scene sets its own).
- `scripts\gui\menu\options.gui` + `lang\gui_xbox360.csv`: V-Sync yes/no item under blood and Subtitle size
  (Normal/Large/Larger, `settings.subsize` 0/1/2) under it, applied live with `game_set_settings(settings, 1)`.

## default.xex: V-Sync and subtitle size

The settings code copies fixed field lists between the global settings DataBlock and the Lua table, so `vsync`
(read from `settings.blk`, default yes) never reaches the scripts. Four call sites are redirected to a small cave
at `0x825fb820` (zero tail of `.text`; source `data/options_cave.s`, built bytes `data/options_cave.bin`, entry
points `data/options_cave.syms`). `subsize` (real 0/1/2) sits in the `graphics` block next to `vsync`:

| Site | Original call | Cave adds |
|---|---|---|
| `820e8bb4` | `setBool` in the global -> table copy | copies `graphics.vsync` and `graphics.subsize` into the table |
| `820e8f7c` | `setBool` in the table -> global copy | copies the table's `vsync` and `subsize` back (saved with the profile) |
| `820e9190` | `getReal` (gamma) in settings apply | writes the D3D present interval at `device+0x351c` (0 or `0x80000000`) |
| `8235d3cc` | font name -> id when a video's subtitles load | swaps the cutscene font for `subtitle_l` / `subtitle_xl` |

## Original and result hashes (SHA-1)

| File | Japanese original | Patched |
|---|---|---|
| `default.xex` | `6fd0b02a7386ed3cc3cc3a26b15cd00c3a36d555` | `70c8438ad886ef9c2d96abab8e678a2313e1061d` |
| `ob.vromfs.bin` | `70707b28ff989d341e3b42647f5760580c01e8c8` | `087cfe4a86818c4bdbc16ca08b23795c71e37fe7` |
| `gui/fonts.720.bin` | `32d5920d86f4138f825f54c268696bb414ac7b99` | `cdfb873f51ea21f830e88a8f1f4c914ac5e28258` |
| `gui/fonts.960.bin` | `b76e8d5a202221f5d577362faeb0b4d9d73a18d8` | `6afb034ed5b942a669dcb2451042dd364433a7d7` |
| `gui/fonts.1080.bin` | `03eb1a62d7d404a02b1c7541e79ffa8bfc3712f9` | `6d27008be8b49c103712b80b673c6dbbd6af33eb` |

## Command line

```
python xblades_patch.py <game folder or default.xex>
python xblades_patch.py --undo <game folder or default.xex>
python lib/vcdiff.py <source> <patch> <out>     (the font patches also work with xdelta3 -d)
```

The font patches were made with `xdelta3 -e -9 -S none -A -s <japanese> <english> <patch>`.

## Licenses

- The scripts are MIT (`LICENSE`).
- `lib/xexcommon.py`, `lib/xexbuild.py` and `lib/xexverify.py` follow Xenia's code (BSD, `lib/LICENSE-xenia.txt`).
- `lib/lzx.py` is a port of libmspack's LZX decoder (LGPL-2.1, `lib/LICENSE-libmspack-LGPL-2.1.txt`).
