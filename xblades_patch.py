#!/usr/bin/env python3
"""xblades_patch.py: Japanese-to-English retranslation of X-Blades with its Japanese voices (Xbox 360, Japanese release).

  python xblades_patch.py <game folder or its default.xex>          patch
  python xblades_patch.py --undo <game folder or its default.xex>   put the original files back

Changes five files in the game folder: default.xex, ob.vromfs.bin and gui\\fonts.{720,960,1080}.bin.
Each original is kept beside it as <name>.bak, and a second run starts again from the .bak files.
Nothing is written unless every file is recognised and every result matches the tested build.
"""
import contextlib
import hashlib
import io
import os
import sys
import zlib

HERE = os.path.dirname(os.path.abspath(__file__))
LIB = os.path.join(HERE, "lib")
DATA = os.path.join(HERE, "data")
sys.path.insert(0, LIB)

VERSION = "1.2"

# (path in the game folder, SHA-1 of the Japanese original, SHA-1 of the tested result)
FILES = [
    ("default.xex",         "6fd0b02a7386ed3cc3cc3a26b15cd00c3a36d555", "70c8438ad886ef9c2d96abab8e678a2313e1061d"),
    ("ob.vromfs.bin",       "70707b28ff989d341e3b42647f5760580c01e8c8", "087cfe4a86818c4bdbc16ca08b23795c71e37fe7"),
    ("gui/fonts.720.bin",   "32d5920d86f4138f825f54c268696bb414ac7b99", "cdfb873f51ea21f830e88a8f1f4c914ac5e28258"),
    ("gui/fonts.960.bin",   "b76e8d5a202221f5d577362faeb0b4d9d73a18d8", "6afb034ed5b942a669dcb2451042dd364433a7d7"),
    ("gui/fonts.1080.bin",  "03eb1a62d7d404a02b1c7541e79ffa8bfc3712f9", "6d27008be8b49c103712b80b673c6dbbd6af33eb"),
]
# ob.vromfs.bin is zlib data: another zlib version may pack the same contents into other bytes,
# so its unpacked contents are checked instead when the file hash differs.
VROMFS_INNER_SHA1 = "ce824f6cd4796da9d326b8ed7049a6c3689254fa"
CAVE_SHA1 = "5151a6bb19ff35f3e94b292dc879ed80839576c4"


class PatchError(Exception):
    pass


def sha1(data):
    return hashlib.sha1(data).hexdigest()


def read(path):
    with open(path, "rb") as f:
        return f.read()


def game_folder(arg):
    p = os.path.abspath(arg.strip().strip('"'))
    if os.path.isfile(p):
        p = os.path.dirname(p)
    if not os.path.isdir(p):
        raise PatchError("Folder not found: %s" % p)
    # default.xex.bak alone: an earlier run was cut off between moving the original and writing the new file
    if not any(os.path.isfile(os.path.join(p, n)) for n in ("default.xex", "default.xex.bak")):
        raise PatchError("There is no default.xex in %s.\nPick the X-Blades game folder." % p)
    return p


def native(folder, rel):
    return os.path.join(folder, *rel.split("/"))


def is_tested_vromfs(data):
    """True if data unpacks to the tested contents, whichever zlib packed it."""
    try:
        return sha1(zlib.decompress(data[16:])) == VROMFS_INNER_SHA1
    except zlib.error:
        return False


def load_originals(folder):
    """Returns {rel: original bytes}. Uses <name>.bak when present."""
    originals = {}
    already = 0
    problems = []
    for rel, orig_sha, done_sha in FILES:
        path = native(folder, rel)
        bak = path + ".bak"
        if os.path.isfile(bak):
            data = read(bak)
            if sha1(data) != orig_sha:
                problems.append("%s.bak is not the original Japanese file." % rel)
                continue
            originals[rel] = data
            continue
        if not os.path.isfile(path):
            problems.append("%s is missing." % rel)
            continue
        data = read(path)
        h = sha1(data)
        if h == orig_sha:
            originals[rel] = data
        elif h == done_sha or (rel == "ob.vromfs.bin" and is_tested_vromfs(data)):
            already += 1
            problems.append("%s is already patched, but its .bak (the original) is gone." % rel)
        else:
            problems.append("%s is not the file this patch expects (changed by another tool, or another release)." % rel)
    if problems:
        if already == len(FILES):
            raise PatchError("This game folder is already patched. Nothing to do.")
        raise PatchError("Nothing was changed:\n  " + "\n  ".join(problems) +
                         "\nThis patch needs the files of the Japanese X-Blades disc, unchanged.")
    return originals


@contextlib.contextmanager
def quiet():
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf), contextlib.redirect_stderr(buf):
        yield buf


def build_vromfs(src, tmp):
    import vromfs_patch
    src_path = os.path.join(tmp, "ob.vromfs.in")
    out_path = os.path.join(tmp, "ob.vromfs.out")
    with open(src_path, "wb") as f:
        f.write(src)
    with quiet() as log:
        rc = vromfs_patch.main(["vromfs_patch.py", src_path, out_path])
    if rc != 0:
        raise PatchError("Building ob.vromfs.bin failed:\n" + log.getvalue())
    out = read(out_path)
    if sha1(out) != FILES[1][2] and not is_tested_vromfs(out):
        raise PatchError("The new ob.vromfs.bin does not match the tested build.")
    return out


def build_xex(src, tmp):
    cave = os.path.join(DATA, "options_cave.bin")
    syms = os.path.join(DATA, "options_cave.syms")
    if sha1(read(cave)) != CAVE_SHA1:
        raise PatchError("data\\options_cave.bin is damaged. Download the patch again.")
    src_path = os.path.join(tmp, "default.in.xex")
    out_path = os.path.join(tmp, "default.out.xex")
    with open(src_path, "wb") as f:
        f.write(src)
    with quiet() as log:
        try:
            import xex_patch
            xex_patch.main(src_path, cave, syms, out_path)
        except SystemExit as e:
            raise PatchError("Building default.xex failed: %s\n%s" % (e, log.getvalue()))
    out = read(out_path)
    if sha1(out) != FILES[0][2]:
        raise PatchError("The new default.xex does not match the tested build.")
    return out


def build_font(rel, src):
    import fonts_big
    import vcdiff
    name = os.path.basename(rel)
    patch = os.path.join(DATA, "fonts", name[:-len(".bin")] + ".vcdiff")
    try:
        # the English release's fonts, then the two bigger subtitle fonts made from "system"
        out = fonts_big.add_big(vcdiff.decode(src, read(patch)))
    except (OSError, ValueError, SystemExit) as e:
        raise PatchError("Building %s failed: %s" % (rel, e))
    want = [f[2] for f in FILES if f[0] == rel][0]
    if sha1(out) != want:
        raise PatchError("The new %s does not match the tested build." % rel)
    return out


def patch(folder):
    originals = load_originals(folder)
    import tempfile
    results = {}
    with tempfile.TemporaryDirectory(prefix="xblades_patch_") as tmp:
        print("Checking your files ... OK")
        print("Building default.xex (V-Sync and subtitle size options) ...")
        results["default.xex"] = build_xex(originals["default.xex"], tmp)
        print("Building ob.vromfs.bin (English text, subtitles, banter) ...")
        results["ob.vromfs.bin"] = build_vromfs(originals["ob.vromfs.bin"], tmp)
        print("Building the English fonts ...")
        for rel in ("gui/fonts.720.bin", "gui/fonts.960.bin", "gui/fonts.1080.bin"):
            results[rel] = build_font(rel, originals[rel])
    # Everything is built and checked. Write every new file before moving an original: if the
    # drive fills up, the game folder is still as it was.
    try:
        for rel, _, _ in FILES:
            with open(native(folder, rel) + ".new", "wb") as f:
                f.write(results[rel])
    except OSError:
        for rel, _, _ in FILES:
            with contextlib.suppress(OSError):
                os.remove(native(folder, rel) + ".new")
        raise
    for rel, _, _ in FILES:
        path = native(folder, rel)
        if not os.path.isfile(path + ".bak"):
            os.replace(path, path + ".bak")
        os.replace(path + ".new", path)
        print("  patched %s" % rel)
    print("\nDone. Copy the game folder back to your console.\n"
          "Keep the .bak files on your PC: undo_patch.bat needs them.")


def undo(folder):
    restore, missing = [], []
    for rel, orig_sha, _ in FILES:
        path = native(folder, rel)
        bak = path + ".bak"
        if os.path.isfile(bak):
            if sha1(read(bak)) != orig_sha:
                raise PatchError("%s.bak is not the original Japanese file. Nothing was changed." % rel)
            restore.append(rel)
        elif not os.path.isfile(path) or sha1(read(path)) != orig_sha:
            missing.append(rel)
    if not restore:
        raise PatchError("No .bak files here: this folder was never patched, was already restored,\n"
                         "or its .bak files were deleted.")
    if missing:
        raise PatchError("Some .bak files are missing (%s). Nothing was changed." % ", ".join(missing))
    for rel in restore:
        path = native(folder, rel)
        os.replace(path + ".bak", path)
        print("  restored %s" % rel)
    print("\nDone. The game folder holds the original Japanese files again.")


def main(argv):
    print("X-Blades Japanese-to-English retranslation %s\n" % VERSION)
    args = argv[1:]
    mode = "patch"
    if args and args[0] == "--undo":
        mode = "undo"
        args = args[1:]
    if len(args) != 1:
        print(__doc__.strip())
        return 2
    try:
        folder = game_folder(args[0])
        print("Game folder: %s\n" % folder)
        if mode == "undo":
            undo(folder)
        else:
            patch(folder)
    except (PatchError, OSError) as e:
        print("ERROR: %s" % e)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
