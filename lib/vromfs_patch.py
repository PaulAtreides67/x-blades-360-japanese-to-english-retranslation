#!/usr/bin/env python3
"""Patch X-Blades (Xbox 360, Japanese) ob.vromfs.bin so the text shows in
English while the voices stay Japanese.

Usage:
  python vromfs_patch.py <input ob.vromfs.bin> <output ob.vromfs.bin>
  python vromfs_patch.py --selftest <ob.vromfs.bin>

Stdlib only. Tables and timing files are read from ..\\data.
"""
import csv
import io
import os
import struct
import sys
import zlib

DATA_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data")

MAGIC = b"VRFSX360"
HDR_LEN = 16


class EditError(Exception):
    pass


def _align16(n):
    return (n + 15) // 16 * 16


def _u32(buf, off):
    return struct.unpack_from(">I", buf, off)[0]


# ---------------------------------------------------------------- container

def _unpack_inner(inner):
    if len(inner) < 16:
        raise ValueError("inner blob too small")
    names_off = _u32(inner, 0)
    count = _u32(inner, 4)
    data_off = _u32(inner, 8)
    count2 = _u32(inner, 12)
    if count != count2:
        raise ValueError("names count %d != data count %d" % (count, count2))
    entries = []
    for i in range(count):
        p = _u32(inner, names_off + 4 * i)
        end = inner.index(b"\x00", p)
        name = inner[p:end].decode("latin-1")
        doff = _u32(inner, data_off + 8 * i)
        dsize = _u32(inner, data_off + 8 * i + 4)
        if doff + dsize > len(inner):
            raise ValueError("entry %r data runs past end of blob" % name)
        entries.append((name, bytes(inner[doff:doff + dsize])))
    return entries


def _pack_inner(entries):
    count = len(entries)
    # 16-byte header, then the name pointer table right after it.
    out = bytearray(0x10 + 4 * count)
    ptrs = []
    for name, _ in entries:
        ptrs.append(len(out))
        out += name.encode("latin-1") + b"\x00"
    for i, p in enumerate(ptrs):
        struct.pack_into(">I", out, 0x10 + 4 * i, p)
    # Data table, 16-byte aligned, after the name strings.
    out += b"\x00" * (_align16(len(out)) - len(out))
    data_off = len(out)
    out += b"\x00" * (8 * count)
    # File data, each file 16-byte aligned.
    for i, (_, data) in enumerate(entries):
        out += b"\x00" * (_align16(len(out)) - len(out))
        start = len(out)
        out += data
        struct.pack_into(">II", out, data_off + 8 * i, start, len(data))
    out += b"\x00" * (_align16(len(out)) - len(out))
    struct.pack_into(">II", out, 0, 0x10, count)
    struct.pack_into(">II", out, 8, data_off, count)
    return bytes(out)


def unpack(raw):
    """raw file bytes -> list of (name, data)."""
    if len(raw) < HDR_LEN or raw[:8] != MAGIC:
        raise ValueError("not a VRFSX360 container")
    usize = _u32(raw, 8)
    zsize = _u32(raw, 12)
    if zsize != len(raw) - HDR_LEN:
        raise ValueError("header zlib size %d != file size - 16 (%d)"
                         % (zsize, len(raw) - HDR_LEN))
    inner = zlib.decompress(raw[HDR_LEN:])
    if len(inner) != usize:
        raise ValueError("header uncompressed size %d != %d"
                         % (usize, len(inner)))
    return _unpack_inner(inner)


def pack(entries):
    """list of (name, data) -> file bytes (zlib level 9)."""
    inner = _pack_inner(entries)
    z = zlib.compress(inner, 9)
    return MAGIC + struct.pack(">II", len(inner), len(z)) + z


# ---------------------------------------------------------------- edits

def crlf(lines):
    return "".join(line + "\r\n" for line in lines)


CSV_LINE = b'"langid/English";"English"\r\n'

# (edit number, file name inside ob.vromfs.bin, kind, payload)
# kind "replace": payload = list of (old, new); each old must occur exactly once.
# kind "csv_append": append CSV_LINE to the file.
# Current scheme: the Japanese column of every lang CSV is overwritten with the
# English column (swap_csv), and the English font bins (gui/fonts.*.bin, shipped
# beside ob.vromfs.bin) replace the Japanese ones, whose fonts only hold the
# glyphs the Japanese text needs. Edit 8 aliases the Japanese-only font names
# to fonts that exist in the English bins.
EDITS = [
    (8, "gui\\fonts.blk", "replace", [
        ('  "system_i":t="system"\r\n',
         '  "system_i":t="system"\r\n'
         '  "subtitle":t="system"\r\n'
         '  "system_eng":t="system"\r\n'
         '  "script_reg_small_digits":t="script_reg_small"\r\n'),
    ]),
    # Edit 9: no camera motion blur in normal play. The default blur speed
    # factors become zero; the curse scene (common\cursecs.nut) still sets its
    # own factors for its effect and then calls set_default_motion_blur() again.
    (9, "scripts\\levels\\common.nut", "replace", [
        ('function set_default_motion_blur()\r\n{\r\n'
         '  ::postfx.setMotionBlurFrameK(-50);\r\n'
         '  ::postfx.setAfterGlowFadeSpeed(1500);\r\n'
         '  ::postfx.setMotionBlurSpeedK(::Point3(0.001*0.75, 0.001, 0.005), 0.15, 0.15);\r\n',
         'function set_default_motion_blur()\r\n{\r\n'
         '  ::postfx.setMotionBlurFrameK(-50);\r\n'
         '  ::postfx.setAfterGlowFadeSpeed(1500);\r\n'
         '  ::postfx.setMotionBlurSpeedK(::Point3(0.0, 0.0, 0.0), 0.0, 0.0);\r\n'),
    ]),
    # Edit 10: V-SYNC yes/no under Blood on the Options settings page.
    # settings.vsync only reaches native code with the patched default.xex
    # (data\options_cave.s copies it between the Lua table, the settings blk
    # and the profile, and writes the D3D present interval). Mode 1 = live apply.
    (10, "scripts\\gui\\menu\\options.gui", "replace", [
        ('          OptionsScreen.settings.blood = OptionsScreen.string_to_bool(val)\r\n'
         '        end,\r\n'
         '        page = "settings",\r\n'
         '      })\r\n',
         '          OptionsScreen.settings.blood = OptionsScreen.string_to_bool(val)\r\n'
         '        end,\r\n'
         '        page = "settings",\r\n'
         '      })\r\n'
         '\r\n'
         '     add_item(settingsNode, {\r\n'
         '        name="vsync",\r\n'
         '        selected="yes",\r\n'
         '        itemHeight=90,\r\n'
         '        items = { "yes", "no" },\r\n'
         '        changed = function(val)\r\n'
         '          OptionsScreen.settings.vsync = OptionsScreen.string_to_bool(val)\r\n'
         '          game_set_settings(OptionsScreen.settings, 1)\r\n'
         '        end,\r\n'
         '        page = "settings",\r\n'
         '      })\r\n'
         # SUBTITLE SIZE under V-SYNC. settings.subsize (0/1/2) is carried by the patched
         # default.xex (data\options_cave.s); the cutscene font is picked when a video
         # starts, the boss-taunt font when a taunt starts (apply_dialog_sync).
         '\r\n'
         '     add_item(settingsNode, {\r\n'
         '        name="subsize",\r\n'
         '        selected="subsize0",\r\n'
         '        itemHeight=90,\r\n'
         '        items = { "subsize0", "subsize1", "subsize2" },\r\n'
         '        changed = function(val)\r\n'
         '          OptionsScreen.settings.subsize = tonumber(string.sub(val, 8))\r\n'
         '          game_set_settings(OptionsScreen.settings, 1)\r\n'
         '        end,\r\n'
         '        page = "settings",\r\n'
         '      })\r\n'),
        ('  set_list_value(baseWin:findNode("blood"), OptionsScreen.bool_to_string(OptionsScreen.settings.blood))\r\n',
         '  set_list_value(baseWin:findNode("blood"), OptionsScreen.bool_to_string(OptionsScreen.settings.blood))\r\n'
         '  set_list_value(baseWin:findNode("vsync"), OptionsScreen.bool_to_string(OptionsScreen.settings.vsync))\r\n'
         '  set_list_value(baseWin:findNode("subsize"), "subsize"..math.floor(OptionsScreen.settings.subsize or 0))\r\n'),
    ]),
    # Edit 11: captions for the V-SYNC and SUBTITLE SIZE items and the three
    # size names (<item>_options_button), every column.
    (11, "lang\\gui_xbox360.csv", "replace", [
        ('"blood_list_caption";',
         '"vsync_list_caption";' + '"V-Sync";' * 11 + '\r\n'
         '"subsize_list_caption";' + '"Subtitle size";' * 11 + '\r\n'
         '"subsize0_options_button";' + '"Normal";' * 11 + '\r\n'
         '"subsize1_options_button";' + '"Large";' * 11 + '\r\n'
         '"subsize2_options_button";' + '"Larger";' * 11 + '\r\n'
         '"blood_list_caption";'),
    ]),
]

# Cutscene subtitle timings: video\<name>.sub.blk entries are replaced by
# tools\retimed\<name>.sub.blk (made by tools\retime_subs.py) when present.
RETIMED_DIR = os.path.join(DATA_DIR, "retimed")
# Cutscene subtitle text: key<TAB>English text, translated from the Japanese voice.
SUBS_TSV = os.path.join(DATA_DIR, "subs_en_from_jp.tsv")
# Voice line text: key<TAB>English text, translated from the Japanese voice.
VOICE_TSV = os.path.join(DATA_DIR, "voice_en_from_jp.tsv")
# (csv entry name, table file, label for the log) overridden in <Japanese>.
TEXT_OVERRIDES = [
    ("lang\\subtitles.csv", SUBS_TSV, "subtitle"),
    ("lang\\voice.csv", VOICE_TSV, "voice"),
]
VIDEO_PREFIX = "video\\"
SUB_SUFFIX = ".sub.blk"


def apply_video_retimes(files):
    """Replace each video\\<name>.sub.blk entry with the retimed file of the
    same name, if one exists. Returns list of log lines."""
    log = []
    for n in sorted(files):
        if not (n.startswith(VIDEO_PREFIX) and n.endswith(SUB_SUFFIX)):
            continue
        base = n[len(VIDEO_PREFIX):]
        path = os.path.join(RETIMED_DIR, base)
        if not os.path.isfile(path):
            continue
        with open(path, "rb") as f:
            files[n] = f.read()
        log.append("retimed subtitles: %s (%d bytes)" % (n, len(files[n])))
    return log


# Boss banter: the HUD shows voice/<key>, and the game appends "S" to the key
# at each FMOD sync point of the clip (key_0 -> key_0S -> key_0SS). The English
# FSB clips carry those sync points, the Japanese ones carry none, so only the
# first part ever showed. tools\banter_sync.tsv gives each part's start time in
# the Japanese clip; the HUD script switches the key on a timer instead. The
# stock text box also sat right of centre (40%..90% of the width): now 5%..95% (room for the
# bigger SUBTITLE SIZE fonts; the text is centred in it).
SYNC_TSV = os.path.join(DATA_DIR, "banter_sync.tsv")
DIALOG_GUI = "scripts\\gui\\hud\\hud_dialog.gui"


def load_sync_table(path):
    rows = []
    seen = set()
    with open(path, encoding="utf-8") as f:
        for no, line in enumerate(f, 1):
            line = line.rstrip("\r\n")
            if not line.strip() or line.startswith("#"):
                continue
            parts = line.split("\t")
            key = parts[0]
            if not key or any(c not in "abcdefghijklmnopqrstuvwxyz0123456789_" for c in key):
                raise EditError("%s:%d: bad key %r" % (path, no, key))
            if key in seen:
                raise EditError("%s:%d: duplicate key %s" % (path, no, key))
            seen.add(key)
            if not 2 <= len(parts) <= 3:
                raise EditError("%s:%d: need 1 or 2 times" % (path, no))
            try:
                times = [float(p) for p in parts[1:]]
            except ValueError:
                raise EditError("%s:%d: bad time" % (path, no))
            prev = 0.0
            for t in times:
                if not t > prev:
                    raise EditError("%s:%d: times must be > 0 and increasing" % (path, no))
                prev = t
            rows.append((key, times))
    if not rows:
        raise EditError("%s: no rows" % path)
    return rows


def _replace_once(data, old_s, new_s, what):
    old = old_s.encode("ascii")
    cnt = data.count(old)
    if cnt != 1:
        raise EditError("%s: old text found %d times, expected 1 (%r)"
                        % (what, cnt, old_s[:60]))
    return data.replace(old, new_s.encode("ascii"), 1)


def apply_dialog_sync(files):
    if DIALOG_GUI not in files:
        raise EditError("%s not found" % DIALOG_GUI)
    rows = load_sync_table(SYNC_TSV)
    data = files[DIALOG_GUI]
    data = _replace_once(
        data,
        crlf(["  size  =  {PW(50), scale.SY(160)},",
              "  offset = {PW(10), scale.SY(80)},"]),
        crlf(["  size  =  {PW(90), scale.SY(160)},",
              "  offset = {PW(5), scale.SY(80)},"]),
        DIALOG_GUI + " layout")
    table = ["-- JP voice clips have no FMOD sync points: switch key -> keyS -> keySS by time (seconds)",
             "local dialog_sync = {"]
    for key, times in rows:
        table.append('  ["%s"] = {%s},' % (key, ", ".join("%.2f" % t for t in times)))
    table += ["}",
              "-- SUBTITLE SIZE option (settings.subsize): font for each size, picked when a taunt starts",
              'local dialog_fonts = {[1] = "subtitle_l", [2] = "subtitle_xl"}',
              "local dialog_cur = nil",
              "local dialog_time = 0",
              ""]
    head = ["local function update(dt)",
            '  local dialog_text = call_squirrel("get_dialog_text", true)']
    timer = ["  if dialog_text ~= dialog_cur then",
             "    dialog_cur = dialog_text",
             "    dialog_time = 0",
             "    if dialog_text then",
             "      local ok, s = pcall(game_get_settings)",
             '      local f = "system"',
             "      if ok and s and s.subsize then f = dialog_fonts[s.subsize] or f end",
             "      dialogText.baseFont = f",
             "      dialogText0.baseFont = f",
             "      dialogText1.baseFont = f",
             "      dialogText2.baseFont = f",
             "      dialogText3.baseFont = f",
             "    end",
             "  else",
             "    dialog_time = dialog_time + dt",
             "  end",
             "  if dialog_text then",
             "    local sync = dialog_sync[dialog_text]",
             "    if sync then",
             "      for i=1, table.getn(sync) do",
             "        if dialog_time >= sync[i] then",
             '          dialog_text = dialog_text.."S"',
             "        end",
             "      end",
             "    end",
             "  end"]
    data = _replace_once(data, crlf(head), crlf(table + head + timer),
                         DIALOG_GUI + " update")
    files[DIALOG_GUI] = data
    return ["dialog sync: %s (%d clips, centred)" % (DIALOG_GUI, len(rows))]


# Set by main() at run time: the lang CSVs whose bytes actually changed.
EDITED_FILES = []

QUOTE = 0x22
SEMI = 0x3B
CR = 0x0D
LF = 0x0A


def _scan_rows(data):
    """Quote-aware byte scanner for ';'-separated CSV. Returns one list per row;
    each row is a list of (start, end) byte offsets of its fields, quotes
    included. Nothing is re-serialised. An empty line gives an empty row."""
    rows = []
    n = len(data)
    i = 0
    while i < n:
        fields = []
        while True:
            start = i
            if i < n and data[i] == QUOTE:
                j = i + 1
                while True:
                    k = data.find(b'"', j)
                    if k < 0:
                        raise EditError("unterminated quoted field at byte %d" % start)
                    if k + 1 < n and data[k + 1] == QUOTE:
                        j = k + 2  # escaped "" inside the field
                        continue
                    break
                end = k + 1
            else:
                end = i
                while end < n and data[end] not in (SEMI, CR, LF):
                    end += 1
            if end < n and data[end] not in (SEMI, CR, LF):
                raise EditError("unexpected byte after field at byte %d" % end)
            is_empty_line = (end == start and not fields
                             and (end >= n or data[end] in (CR, LF)))
            if not is_empty_line:
                fields.append((start, end))
            if end < n and data[end] == SEMI:
                i = end + 1
                continue
            if end >= n:
                i = end
            elif data[end] == CR:
                if end + 1 < n and data[end + 1] == LF:
                    i = end + 2
                else:
                    raise EditError("lone CR at byte %d" % end)
            else:
                i = end + 1
            break
        rows.append(fields)
    return rows


def _field_content(data, span):
    """Raw field bytes with the surrounding quotes stripped (escapes kept)."""
    s, e = span
    raw = data[s:e]
    if len(raw) >= 2 and raw[:1] == b'"':
        return raw[1:-1]
    return raw


def _verify_swap(data, out, jp, en):
    """Re-parse input and output with the csv module and check the swap."""
    def parse(b):
        return list(csv.reader(io.StringIO(b.decode("utf-8"), newline=""),
                               delimiter=";"))
    before = parse(data)
    after = parse(out)
    if len(before) != len(after):
        raise EditError("self-check: row count %d -> %d" % (len(before), len(after)))
    for r, (a, b) in enumerate(zip(before, after)):
        if len(a) != len(b):
            raise EditError("self-check: row %d field count %d -> %d"
                            % (r, len(a), len(b)))
        swapped = r > 0 and len(a) > max(jp, en) and a[en] != ""
        for f in range(len(a)):
            if f == jp and swapped:
                expect = a[en]
            else:
                expect = a[f]
            if b[f] != expect:
                raise EditError("self-check: row %d field %d mismatch (%r != %r)"
                                % (r, f, b[f][:60], expect[:60]))


def _swap_csv_counted(data):
    """Returns (new bytes, number of rows swapped)."""
    if not data:
        return data, 0
    try:
        data.decode("utf-8")
    except UnicodeDecodeError as e:
        raise EditError("csv is not UTF-8: %s" % e)
    rows = _scan_rows(data)
    if not rows:
        return data, 0
    jp = en = None
    for idx, span in enumerate(rows[0]):
        name = _field_content(data, span).decode("utf-8")
        if name == "<Japanese>" and jp is None:
            jp = idx
        elif name == "<English|standard>" and en is None:
            en = idx
    if jp is None or en is None:
        return data, 0

    pieces = []
    last = 0
    swapped = 0
    for row in rows[1:]:
        if len(row) <= jp or len(row) <= en:
            continue  # short row: no Japanese field, or no English field
        if not _field_content(data, row[en]):
            continue  # English empty: keep the Japanese text
        js, je = row[jp]
        es, ee = row[en]
        pieces.append(data[last:js])
        pieces.append(data[es:ee])
        last = je
        swapped += 1
    pieces.append(data[last:])
    out = b"".join(pieces)
    _verify_swap(data, out, jp, en)
    return out, swapped


def swap_csv(data):
    """Replace the Japanese field of each row with its English field (raw
    quoted bytes copied as-is). Header row untouched; returns data unchanged
    if the header lacks <Japanese> or <English|standard>."""
    return _swap_csv_counted(data)[0]


def load_subs_table(path):
    """Read key<TAB>text lines (UTF-8) into a dict. Raises EditError on a bad
    line, a duplicate key, a '"' in the text, or a missing file."""
    if not os.path.isfile(path):
        raise EditError("text table file not found: %s" % path)
    with open(path, "rb") as f:
        raw = f.read()
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError as e:
        raise EditError("text table file is not UTF-8: %s" % e)
    table = {}
    for lineno, line in enumerate(text.split("\n"), 1):
        line = line.rstrip("\r")
        if line == "":
            continue
        parts = line.split("\t")
        if len(parts) != 2:
            raise EditError("%s:%d: expected exactly one tab" % (path, lineno))
        key, value = parts
        if '"' in value:
            raise EditError("%s:%d: text contains a double quote" % (path, lineno))
        if key in table:
            raise EditError("%s:%d: duplicate key %s" % (path, lineno, key))
        table[key] = value
    if not table:
        raise EditError("no rows in %s" % path)
    return table


def override_subtitles(data, table):
    """Replace the <Japanese> field of each row whose key (field 0) is in table
    with table[key], as a quoted CSV field. Every key must match exactly one
    row. Returns (new bytes, number of rows replaced)."""
    try:
        data.decode("utf-8")
    except UnicodeDecodeError as e:
        raise EditError("override csv is not UTF-8: %s" % e)
    rows = _scan_rows(data)
    if not rows:
        raise EditError("override csv has no rows")
    jp = None
    for idx, span in enumerate(rows[0]):
        if _field_content(data, span).decode("utf-8") == "<Japanese>" and jp is None:
            jp = idx
    if jp is None:
        raise EditError("override csv header has no <Japanese> field")

    matches = []  # (key, start, end) of the Japanese field to replace
    count = {}
    for row in rows[1:]:
        if len(row) <= jp:
            continue
        key = _field_content(data, row[0]).decode("utf-8")
        if key not in table:
            continue
        count[key] = count.get(key, 0) + 1
        matches.append((key, row[jp][0], row[jp][1]))

    missing = sorted(k for k in table if k not in count)
    dups = sorted(k for k, c in count.items() if c > 1)
    if missing or dups:
        raise EditError("subtitle keys: %d missing %r, %d seen twice %r"
                        % (len(missing), missing[:10], len(dups), dups[:10]))

    pieces = []
    last = 0
    for key, js, je in matches:
        pieces.append(data[last:js])
        pieces.append(b'"' + table[key].encode("utf-8") + b'"')
        last = je
    pieces.append(data[last:])
    out = b"".join(pieces)

    # Self-check with the csv module: same rows and field counts, only the
    # Japanese field of overridden rows changed, and it holds the new text.
    def parse(b):
        return list(csv.reader(io.StringIO(b.decode("utf-8"), newline=""),
                               delimiter=";"))
    before = parse(data)
    after = parse(out)
    if len(before) != len(after):
        raise EditError("override self-check: row count %d -> %d"
                        % (len(before), len(after)))
    replaced = 0
    for r, (a, b) in enumerate(zip(before, after)):
        if len(a) != len(b):
            raise EditError("override self-check: row %d field count %d -> %d"
                            % (r, len(a), len(b)))
        is_override = r > 0 and len(a) > jp and a[0] in table
        if is_override:
            replaced += 1
        for f in range(len(a)):
            if is_override and f == jp:
                if b[f] != table[a[0]]:
                    raise EditError("override self-check: row %d Japanese field "
                                    "is not the new text" % r)
            elif b[f] != a[f]:
                raise EditError("override self-check: row %d field %d changed"
                                % (r, f))
    if replaced != len(matches):
        raise EditError("override self-check: %d rows replaced, expected %d"
                        % (replaced, len(matches)))
    return out, replaced


def apply_edits(files):
    """files: dict name -> bytes (mutated copy). Returns list of log lines."""
    log = []
    for no, fname, kind, payload in EDITS:
        if fname not in files:
            raise EditError("edit %d: file %s not found" % (no, fname))
        data = files[fname]
        if kind == "replace":
            for old_s, new_s in payload:
                old = old_s.encode("utf-8")
                new = new_s.encode("utf-8")
                cnt = data.count(old)
                if cnt != 1:
                    raise EditError("edit %d: %s: old text found %d times, "
                                    "expected exactly 1 (%r)"
                                    % (no, fname, cnt, old_s[:60]))
                data = data.replace(old, new, 1)
        elif kind == "csv_append":
            if b'"langid/English"' in data:
                raise EditError("edit %d: %s: \"langid/English\" already present"
                                % (no, fname))
            if not data.endswith(b"\r\n"):
                data += b"\r\n"
            data += CSV_LINE
        else:
            raise EditError("edit %d: unknown kind %s" % (no, kind))
        files[fname] = data
        log.append("edit %d applied: %s" % (no, fname))
    return log


# ---------------------------------------------------------------- CLI

def _read(path):
    with open(path, "rb") as f:
        return f.read()


def _first_diff(a, b):
    n = min(len(a), len(b))
    for i in range(n):
        if a[i] != b[i]:
            return "first difference at inner offset 0x%x (orig 0x%02x, repacked 0x%02x)" % (i, a[i], b[i])
    return "lengths differ: orig %d, repacked %d" % (len(a), len(b))


def selftest(path):
    raw = _read(path)
    orig = unpack(raw)
    inner_orig = zlib.decompress(raw[HDR_LEN:])
    inner_new = _pack_inner(orig)
    if inner_new != inner_orig:
        print("FAIL: repacked inner blob differs: " + _first_diff(inner_orig, inner_new))
        return 1
    again = unpack(pack(orig))
    if [n for n, _ in again] != [n for n, _ in orig]:
        print("FAIL: names differ after repack")
        return 1
    for (n, d1), (_, d2) in zip(orig, again):
        if d1 != d2:
            print("FAIL: data differs after repack for %s" % n)
            return 1
    print("OK: %d entries, repacked inner blob identical (%d bytes)"
          % (len(orig), len(inner_orig)))
    return 0


def _same_path(a, b):
    return os.path.normcase(os.path.realpath(a)) == os.path.normcase(os.path.realpath(b))


def main(argv):
    if len(argv) == 3 and argv[1] == "--selftest":
        return selftest(argv[2])
    if len(argv) != 3:
        print("usage: make_patch.py <input> <output>\n"
              "       make_patch.py --selftest <input>", file=sys.stderr)
        return 2
    global EDITED_FILES
    src, dst = argv[1], argv[2]
    if _same_path(src, dst):
        print("ERROR: output path equals input path; refusing", file=sys.stderr)
        return 2

    try:
        entries = unpack(_read(src))
        names = [n for n, _ in entries]
        files = {}
        for n, d in entries:
            files[n] = d
        # Edit only copies; the source entries are kept for verification.
        orig = dict(entries)
        log = apply_edits(files)
        log += apply_video_retimes(files)
        log += apply_dialog_sync(files)
        # Files changed by EDITS (e.g. gui\fonts.blk) must count as edited too,
        # or the verification below rejects them as "non-edited file changed".
        changed = [n for n in names if files[n] != orig[n]]
        for n in names:
            low = n.lower()
            if low.startswith("lang\\") and low.endswith(".csv"):
                new_data, count = _swap_csv_counted(files[n])
                log.append("swapped %s: %d rows" % (n, count))
                if new_data != files[n]:
                    files[n] = new_data
                    changed.append(n)
        for csv_name, table_path, label in TEXT_OVERRIDES:
            found = [n for n in names if n.lower() == csv_name.lower()]
            if not found:
                raise EditError("%s not found" % csv_name)
            sub_name = found[0]
            sub_table = load_subs_table(table_path)
            new_data, count = override_subtitles(files[sub_name], sub_table)
            log.append("%s text from JP: %d rows" % (label, count))
            if new_data != files[sub_name]:
                files[sub_name] = new_data
                if sub_name not in changed:
                    changed.append(sub_name)
        EDITED_FILES = changed
        new_entries = [(n, files[n]) for n in names]
        out_raw = pack(new_entries)
    except (EditError, ValueError, zlib.error) as e:
        print("ERROR: " + str(e), file=sys.stderr)
        return 1

    d = os.path.dirname(os.path.abspath(dst))
    if d and not os.path.isdir(d):
        os.makedirs(d)
    with open(dst, "wb") as f:
        f.write(out_raw)
    for line in log:
        print(line)

    # Verify the written output.
    out_back = unpack(_read(dst))
    if len(out_back) != len(entries):
        print("ERROR: entry count changed %d -> %d" % (len(entries), len(out_back)), file=sys.stderr)
        return 1
    if [n for n, _ in out_back] != names:
        print("ERROR: entry names or order changed", file=sys.stderr)
        return 1
    for (n, d_in), (_, d_out) in zip(entries, out_back):
        if n in EDITED_FILES:
            if d_in == d_out:
                print("ERROR: edited file unchanged: %s" % n, file=sys.stderr)
                return 1
        elif d_in != d_out:
            print("ERROR: non-edited file changed: %s" % n, file=sys.stderr)
            return 1
    out_raw_back = _read(dst)
    inner_len = len(zlib.decompress(out_raw_back[HDR_LEN:]))
    if _u32(out_raw_back, 8) != inner_len or _u32(out_raw_back, 12) != len(out_raw_back) - HDR_LEN:
        print("ERROR: header sizes wrong", file=sys.stderr)
        return 1
    print("OK")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
