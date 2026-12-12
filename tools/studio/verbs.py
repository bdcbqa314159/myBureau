#!/usr/bin/env python3
"""The only things the dashboard is allowed to do.

A closed list, not a file manager. Every verb is small, validated before
it touches anything, and recorded so it can be taken back — which is what
makes the thing safe to play with, and playing with it is the point.

    place(item, x, y)             move an icon on its desk
    add_image(item, name, data)   a photograph arrives
    reorder(item, names)          01, 02, 03 — and so the icon, which is
                                  the first one
    remove_image(item, name)      to the bin, never unlink
    undo()                        take back the last thing

TWO RULES THAT ARE NOT NEGOTIABLE, because both have bitten this project:

  Every verb touching a project touches EVERY language file it has. A
  position written to `index.md` and not `index.en.md` leaves one language
  on the old spot with nothing to say so.

  Front matter is edited SURGICALLY — the one line, by regex, leaving the
  rest of the file byte for byte. These files carry load-bearing comments
  (read content/_index.md). A parse-and-rewrite would eat them silently.
"""
from __future__ import annotations   # macOS ships 3.9

import json
import os
import pathlib
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import time

ROOT = pathlib.Path(__file__).resolve().parent.parent.parent

sys.path.insert(0, str(ROOT / "tools"))
import filetypes  # noqa: E402
import frontmatter  # noqa: E402
CONTENT = ROOT / "content"
CONFIG = ROOT / "config.toml"
STUDIO = ROOT / ".studio"
JOURNAL = STUDIO / "journal.jsonl"
TRASH = STUDIO / "trash"

# config.toml owns these. See tools/filetypes.py.
IMAGE, VIDEO, DOC = filetypes.IMAGE, filetypes.VIDEO, filetypes.DOC
SPOKEN_FOR = filetypes.SPOKEN_FOR
ON_A_CANVAS = filetypes.SPOKEN_FOR_ON_A_CANVAS

# What to say when she hands over something the site cannot show. A list
# of permitted extensions is not an answer — it does not say what to do
# with the file in her hand.
NO_USE_FOR = {
    # The site shows a PDF now — but not as a photograph, a wallpaper, an
    # icon or an affiche, which is every caller of this.
    ".pdf": "un PDF s'affiche tout seul, en grand : dépose-le sur la case"
            " du dossier, pas ici.",
    ".psd": "un .psd ne s'affiche pas. Exporte en JPEG.",
    ".ai":  "un .ai ne s'affiche pas. Exporte en JPEG ou en PNG.",
    ".tif": "un .tif ne s'affiche pas. Réexporte en JPEG.",
    ".tiff": "un .tiff ne s'affiche pas. Réexporte en JPEG.",
    ".heic": "un .heic vient de l'iPhone et ne s'affiche pas. Réexporte en JPEG.",
    ".mp3": "le site ne joue pas de son tout seul — seulement la bande d'un film.",
    ".zip": "une archive ne s'affiche pas.",
}


# ---------------------------------------------------------------------
# is the file what its name says it is?
# ---------------------------------------------------------------------
# The extension was the only test, and the extension is the one thing a
# person can change by accident. Rename a PDF or an iPhone .heic to
# .jpg — which is exactly what someone does to make a file "work" — and
# the panel took it, and then `zola build` died on it:
#
#     --> page.html:101  {% set shape = get_image_metadata(path=asset) %}
#
# A broken site, from a drag that said it had worked. So the first bytes
# are read too. This is not security — it is the difference between a
# sentence she can act on and a build that stops.
def sniff(data: bytes) -> str:
    """What this file actually is, by its first bytes. "" if unknown."""
    if data[:3] == b"\xff\xd8\xff":
        return "jpeg"
    if data[:8] == b"\x89PNG\r\n\x1a\n":
        return "png"
    if data[:6] in (b"GIF87a", b"GIF89a"):
        return "gif"
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "webp"
    if data[:4] == b"%PDF":
        return "pdf"
    if data[:4] == b"\x1a\x45\xdf\xa3":
        return "webm"
    # the ISO base media family: mp4, m4v, mov, avif and heic all carry a
    # `ftyp` box, and the four characters after it say which
    if data[4:8] == b"ftyp":
        brand = data[8:12]
        if brand[:3] == b"qt ":
            return "mov"
        if brand in (b"avif", b"avis"):
            return "avif"
        if brand in (b"heic", b"heix", b"hevc", b"mif1", b"msf1"):
            return "heic"
        return "mp4"
    head = data[:400].lstrip()
    if head[:5] == b"<?xml" or head[:4] == b"<svg":
        return "svg"
    return ""

# NOT "do the bytes match the extension" — "can the engine use these
# bytes for what this file is for". Those are different questions, and
# the stricter one is wrong: zola reads a PNG carrying a .jpg name
# perfectly well (checked — it builds), so refusing that would be a
# refusal she cannot act on for a file that works.
#
# What it must catch is bytes the engine cannot use in that role at all:
# a PDF or an iPhone .heic named .jpg, a photograph named .mov.
SHOWS_AS_IMAGE = {"jpeg", "png", "gif", "webp", "avif", "svg"}
PLAYS_AS_VIDEO = {"mp4", "mov", "webm"}
READS_AS_DOC = {"pdf"}

ROLE_OF_EXT = {
    "jpg": SHOWS_AS_IMAGE, "jpeg": SHOWS_AS_IMAGE, "png": SHOWS_AS_IMAGE,
    "gif": SHOWS_AS_IMAGE, "webp": SHOWS_AS_IMAGE, "avif": SHOWS_AS_IMAGE,
    "svg": SHOWS_AS_IMAGE,
    "mp4": PLAYS_AS_VIDEO, "m4v": PLAYS_AS_VIDEO, "mov": PLAYS_AS_VIDEO,
    "webm": PLAYS_AS_VIDEO,
    "pdf": READS_AS_DOC,
}

WANTED_HERE = {
    id(SHOWS_AS_IMAGE): "une image",
    id(PLAYS_AS_VIDEO): "une vidéo",
    id(READS_AS_DOC): "un PDF",
}

# What to call the thing she actually handed over, in her language.
IN_FRENCH = {
    "jpeg": "un JPEG", "png": "un PNG", "gif": "un GIF", "webp": "un WebP",
    "avif": "un AVIF", "pdf": "un PDF", "heic": "une photo iPhone (.heic)",
    "mp4": "une vidéo MP4", "mov": "une vidéo QuickTime", "webm": "une vidéo WebM",
    "svg": "un SVG",
}


def must_really_be(name: str, data: bytes) -> None:
    """Refuse bytes the engine cannot use for what this file is called."""
    ext = pathlib.Path(name).suffix.lower().lstrip(".")
    role = ROLE_OF_EXT.get(ext)
    if role is None:
        return                          # not a kind we make claims about
    was = sniff(data)
    if was == "" or was in role:
        # unknown bytes are let through: a format we do not recognise is
        # not the same as a format that is wrong, and the extension lists
        # in config.toml are the real gate
        return
    # the .heic advice already exists and is the right advice
    if was == "heic":
        raise Refused("ce fichier s'appelle .{} mais c'est une photo iPhone :"
                      " un .heic ne s'affiche pas. Réexporte-la en JPEG."
                      .format(ext))
    raise Refused(
        "ce fichier s'appelle .{} mais c'est {} — et ici le site attend {}."
        .format(ext, IN_FRENCH.get(was, "autre chose"),
                WANTED_HERE[id(role)]))


def unusable(ext: str, wanted: str) -> str:
    """The most useful sentence we can offer about a file we refuse."""
    if ext in NO_USE_FOR:
        return NO_USE_FOR[ext]
    return "le site ne sait pas montrer un {} ici — il attend {}.".format(
        ext.lstrip(".") or "fichier sans extension", wanted)


class Refused(Exception):
    """The verb was not allowed. The message is shown to the person."""


# ---------------------------------------------------------------------
# WHAT THE BOUNDARY ASKS OF EVERY INPUT
# ---------------------------------------------------------------------
# Audit 1 found four holes of one shape: some inputs were validated and
# others, of the same kind, were not. A quote was refused in a title and
# written raw into a TOML key. A number was checked in `place_shot` and
# passed to `int()` in `place`. A file name was matched against her
# photographs in `place_shot` and used as a path in `remove_image`.
#
# One place each, so the next verb cannot forget. See specs/the-audit.md.

def number(v, low: float, high: float, what: str) -> float:
    """A number inside its bounds, CLAMPED rather than refused.

    She is dragging: a gesture that ends a little past the edge should
    land on the edge. What IS refused is something that is not a number
    at all, in French — `place` used a bare `int()` and handed her
    `ValueError: invalid literal for int() with base 10: 'beaucoup'`.
    """
    try:
        n = round(float(v), 2)
    except (TypeError, ValueError):
        raise Refused("{} n'est pas un nombre.".format(what))
    if n != n or n in (float("inf"), float("-inf")):
        raise Refused("{} n'est pas un nombre.".format(what))
    return max(low, min(high, n))


def one_line(value: str, what: str) -> str:
    """Text that will sit inside a TOML string, on one line.

    A quote ends the string and a newline ends the line, and either
    writes a header zola refuses — which stops the whole site. Quotes
    were already refused here; NEWLINES WERE NOT, and `title = "a\nb"`
    is not TOML. The gate in atomic() does not catch it: a fence is a
    fence either way, so the file looks well formed and does not parse.
    """
    value = value.strip()
    if '"' in value:
        raise Refused("{} ne peut pas contenir de guillemet droit.".format(what))
    if any(c in value for c in "\n\r") or any(ord(c) < 32 for c in value):
        raise Refused("{} tient sur une seule ligne.".format(what))
    return value


# A FILE NAME as a TOML key. It lived here and the model parsed these
# keys with a regex of its own that knew nothing about the escaping —
# so the panel read back NO description for a photograph the site
# described correctly. One module owns the spelling now.
toml_name = frontmatter.toml_name


# ---------------------------------------------------------------------
# where things may happen
# ---------------------------------------------------------------------

def rel(p: "pathlib.Path | str") -> str:
    """A path as the journal records it: relative to the repository.

    Both sides are resolved first. On macOS /var is a symlink to
    /private/var, so a resolved path and an unresolved root do not compare
    — and the same is true of any repository reached through a symlink.
    """
    return str(pathlib.Path(p).resolve().relative_to(ROOT.resolve()))


def inside(p: "pathlib.Path | str") -> pathlib.Path:
    """Resolve a path and refuse anything outside content/.

    The dashboard is a web server that writes to disk. This is the only
    thing standing between a crafted request and the rest of the disk, so
    it resolves symlinks and compares real paths rather than trusting the
    string it was handed.
    """
    q = (ROOT / pathlib.Path(p)).resolve()
    try:
        q.relative_to(CONTENT.resolve())
    except ValueError:
        raise Refused("ce n'est pas dans le dossier du site.")
    return q


def photographs_in(d: pathlib.Path) -> list:
    """Her photographs in this folder — not ours, not a page of a PDF.

    ON A PAGE THAT HOLDS PHOTOGRAPHS only `icon` is ours: `poster`,
    `wallpaper` and `about` mean nothing on a gallery or a canvas, and
    reserving them there made a file she named `poster.jpg` impossible
    to place, describe or throw away. See
    filetypes.SPOKEN_FOR_ON_A_CANVAS.
    """
    ours = ON_A_CANVAS if holds_photographs(d) else SPOKEN_FOR
    return [f.name for f in sorted(d.iterdir())
            if f.is_file() and f.suffix.lower() in IMAGE
            and f.stem.lower() not in ours
            and f.stem.lower().split("-")[0] != "page"]


def a_project(p: "pathlib.Path | str") -> pathlib.Path:
    d = inside(p)
    if not d.is_dir():
        raise Refused("il n'y a pas de dossier à cet endroit.")
    if not any(d.glob("index*.md")) and not any(d.glob("_index*.md")):
        raise Refused("ce dossier n'est ni un projet ni un bureau.")
    return d


def language_files(d: pathlib.Path) -> list:
    stem = "_index" if (d / "_index.md").exists() else "index"
    return sorted(d.glob(stem + "*.md"))


# ---------------------------------------------------------------------
# writing, carefully
# ---------------------------------------------------------------------

def atomic(p: pathlib.Path, text: str) -> None:
    """Write via a temp file in the same directory, then rename.

    `zola serve` is watching this directory. A plain write is visible
    half-finished, and zola will occasionally read it and flash an error
    at her for something she did not do.

    THE LAST GATE BEFORE THE DISK. Every write the panel makes to a
    content file comes through here — every verb, undo, and nudge — so
    this is the one place that can promise the file it leaves behind is
    one zola will read.

    That sentence was false for a while and the falsehood mattered more
    than the bug: `new_project`, `new_bureau` and the journal rewrite in
    `undo` each wrote directly, so three paths skipped both the rename
    and the front-matter check while the docstring said none did. If a
    write is added, it comes through here. Appending ONE line to the
    journal is the one exception, and it is append-only by design.

    It exists because a content file turned up with its front matter
    gone and the site stopped building: "Couldn't find front matter in
    `_index.en.md`". Nothing in the journal explained it, so rather
    than guess at a cause, the class was closed here.

    THE CAUSE IS KNOWN NOW, 2026-11-14, and it was `retitle`:
    `set_key` anchored with `^\s*`, `\s` matches a newline, and the
    header it edits begins with the newline after the opening fence.
    Every rename ate it. The same file, both times.

    And this gate let it through — it asked whether the text STARTED
    with `+++`, which `+++title = "x"` does. A fence has to be alone on
    its line, which is what _no_front_matter() asks now.

    The temp name carries the pid, because preview.sh hunts for a free
    port and will happily start a SECOND panel on the same repository.
    Two panels sharing one temp name can have one truncate the other's
    half-written file and then rename it into place.
    """
    if p.suffix == ".md" and _under_content(p):
        unfenced = _no_front_matter(text)
        if unfenced:
            raise Refused("je refuse d'écrire {} : {}. Rien n'a été modifié."
                          .format(p.name, unfenced))
    tmp = p.with_name("{}.studio-tmp-{}".format(p.name, os.getpid()))
    tmp.write_text(text, encoding="utf-8")
    os.replace(tmp, p)


def _under_content(p: pathlib.Path) -> bool:
    try:
        p.resolve().relative_to(CONTENT.resolve())
        return True
    except (ValueError, OSError):
        return False


# WHY ZOLA WOULD REFUSE a text, in her words. It lived here and
# look.py had a weaker copy — started with +++, held two of them —
# which is satisfied by `+++title = "x"`, the file that broke the site
# twice. So the tool whose job is to say what will not work reported
# "nothing to report". One reader, in frontmatter.py.
_no_front_matter = frontmatter.why_zola_refuses


def nudge(folder: pathlib.Path) -> None:
    """Make `zola serve` notice something it otherwise will not.

    It watches by modification time, and a MOVED file keeps the time it
    always had — so renaming a directory changes nothing it can see. Left
    alone it serves the old url happily and never renders the new one,
    which looks exactly like the panel having done nothing.

    Rewriting each content file with its own bytes is enough: identical
    content, a new timestamp, one rebuild. Tried before it was written —
    the move alone showed nothing, the nudge brought the new url up and
    turned the old one into a 404.
    """
    for f in sorted(folder.rglob("*index*.md")):
        try:
            atomic(f, f.read_text(encoding="utf-8"))
        except OSError:
            pass


def set_key(text: str, name: str, value, where: str = "ce fichier") -> str:
    """Set one key in the front matter, leaving every other byte alone.

    Three cases, in order: the key is already there; there is an [extra]
    block to put it in; there is neither and one has to be made. Only the
    front matter is ever touched — the split on `+++` is what keeps an
    `x = ` in the body text from being rewritten.
    """
    parts = frontmatter.parts(text)
    if len(parts) < 3:
        raise Refused("{} n'a pas d'en-tête entre les +++ — c'est ce fichier"
                      " qu'il faut réparer.".format(where))
    fm = parts[1]
    line = "{} = {}".format(name, value if isinstance(value, int)
                            else '"{}"'.format(value))
    # `[ \t]*`, NEVER `\s*`. `\s` matches a newline, and the header
    # handed over by parts() BEGINS with the one that follows the
    # opening +++. With re.M the ^ already anchors to a line start, so
    # `\s*` was free to match backwards over that newline and the
    # replacement did not put it back:
    #
    #     +++\ntitle = "myBureau"   ->   +++title = "myStudio"
    #
    # which zola reads as no front matter at all. It bit whichever key
    # sits on the FIRST line of a header, and in every content file on
    # this site that key is `title` — so every rename was one.
    pattern = re.compile(r'^[ \t]*' + re.escape(name) + r'[ \t]*=.*$', re.M)
    if pattern.search(fm):
        fm = pattern.sub(line, fm, count=1)
    elif re.search(r'^\[extra\][ \t]*$', fm, re.M):
        fm = re.sub(r'^(\[extra\][ \t]*)$', r'\1\n' + line, fm, count=1, flags=re.M)
    else:
        fm = fm.rstrip("\n") + "\n\n[extra]\n" + line + "\n"
    parts[1] = fm
    return frontmatter.rejoin(parts)


# ---------------------------------------------------------------------
# taking it back
# ---------------------------------------------------------------------

# How far back Annuler goes, and therefore how much the bin holds. Every
# replaced wallpaper, every binned photograph and every thrown-away
# project used to stay in .studio/trash for the life of the repository —
# nothing ever emptied it, and the biggest things in this project are
# photographs and films.
#
# Bounded here rather than by age: what makes a bin safe to empty is that
# undo can no longer reach into it, and undo reaches exactly as far as the
# journal. So the two are trimmed together, and anything no entry still
# names is gone.
REMEMBERED = 60


def record(verb: str, texts: list, moves: list) -> None:
    """One line per action, holding enough to reverse it.

    The .md files are under a kilobyte, so the whole previous text is
    kept rather than a diff — reversing is then "put it back", with
    nothing to get subtly wrong.
    """
    STUDIO.mkdir(exist_ok=True)
    entry = {"at": time.time(), "verb": verb, "texts": texts, "moves": moves}
    with JOURNAL.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(entry, ensure_ascii=False) + "\n")
    forget_the_oldest()


def forget_the_oldest() -> None:
    """Trim the journal to REMEMBERED, then empty what it no longer names.

    Order matters: the journal is trimmed FIRST and the bin is swept
    against what is left, so a directory is only ever removed once no
    entry can ask for it back.
    """
    if not JOURNAL.exists():
        return
    lines = [l for l in JOURNAL.read_text(encoding="utf-8").splitlines() if l.strip()]
    if len(lines) > REMEMBERED:
        atomic(JOURNAL, "\n".join(lines[-REMEMBERED:]) + "\n")
        lines = lines[-REMEMBERED:]
    if not TRASH.is_dir():
        return
    wanted = set()
    for line in lines:
        try:
            entry = json.loads(line)
        except ValueError:
            continue
        for m in entry.get("moves", []):
            for side in (m.get("from", ""), m.get("to", "")):
                # ".studio/trash/<stamp>/<file>" — the stamp is the folder
                bits = pathlib.PurePosixPath(side).parts
                if len(bits) >= 3 and bits[0] == ".studio" and bits[1] == "trash":
                    wanted.add(bits[2])
    for d in sorted(TRASH.iterdir()):
        if d.is_dir() and d.name not in wanted:
            shutil.rmtree(d, ignore_errors=True)


def undo() -> str:
    if not JOURNAL.exists():
        raise Refused("il n'y a rien à annuler.")
    lines = JOURNAL.read_text(encoding="utf-8").splitlines()
    while lines and not lines[-1].strip():
        lines.pop()
    if not lines:
        raise Refused("il n'y a rien à annuler.")
    entry = json.loads(lines[-1])
    for t in entry["texts"]:
        atomic(ROOT / t["path"], t["before"])

    # THROUGH A HOLDING NAME, every one of them, before anything lands.
    # A reorder is a permutation — 01 became 02 while 02 became 03 — and
    # undoing that with plain renames overwrites a photograph halfway
    # round the cycle. The forward verb stages for the same reason.
    staged = []
    for i, m in enumerate(entry["moves"]):
        src = ROOT / m["to"]
        if not src.exists():
            continue
        if not m["from"]:
            # it did not exist before this verb, so taking the verb back
            # means taking it away — to the bin, like everything else here
            TRASH.mkdir(parents=True, exist_ok=True)
            bin_ = TRASH / str(int(time.time() * 1000))
            bin_.mkdir(exist_ok=True)
            shutil.move(str(src), str(bin_ / src.name))
            continue
        hold = src.with_name(src.name + ".studio-undo-{}".format(i))
        os.replace(src, hold)
        staged.append((hold, ROOT / m["from"]))
    for hold, dst in staged:
        dst.parent.mkdir(parents=True, exist_ok=True)
        os.replace(hold, dst)
        if dst.is_dir():
            nudge(dst)          # undoing a move has the same blind spot
        elif dst.parent.is_dir():
            nudge(dst.parent)
    atomic(JOURNAL, "\n".join(lines[:-1]) + ("\n" if lines[:-1] else ""))
    return entry["verb"]


# ---------------------------------------------------------------------
# the verbs
# ---------------------------------------------------------------------

def place(item: str, x: int, y: int) -> dict:
    d = a_project(item)
    # A POSITION IS A PLACE ON A DESK. A thing inside a folder-page is
    # a stop on a route, ordered by its folder's name, and x/y are read
    # by nothing — `papier calque.pdf` still carries `x = 34, y = 43`
    # from when `travail sélectionné` was a desk.
    if not drawn_as_an_icon(d):
        raise Refused("cette chose n'est pas sur un bureau : elle s'affiche"
                      " dans l'ordre de son nom, sans position.")
    # CLAMPED AND REFUSED BY THE SAME HELPER AS place_shot. This was a
    # bare `int()`, so "beaucoup" reached her as a Python ValueError
    # through the panel's error line — see specs/the-audit.md, F8.
    x = int(number(x, 0, 100, "la position"))
    y = int(number(y, 0, 100, "la position"))
    texts = []
    # WORK OUT EVERY FILE FIRST, WRITE NOTHING UNTIL ALL OF THEM PARSE.
    # This verb touches one file per language, and a refusal halfway
    # through leaves one language moved and the other where it was — the
    # exact half-edit this whole tool exists to remove. It only looked
    # safe because `index.en.md` sorts before `index.md`.
    planned = []
    for f in language_files(d):
        before = f.read_text(encoding="utf-8")
        planned.append((f, before, set_key(set_key(before, "x", x, rel(f)),
                                           "y", y, rel(f))))
    for f, before, after in planned:
        if after != before:
            texts.append({"path": rel(f), "before": before})
            atomic(f, after)
    if texts:
        record("place", texts, [])
    return {"x": x, "y": y, "files": len(texts)}


def retitle(item: str, lang: str, title: str) -> dict:
    """The name under the icon, in one language.

    One language at a time on purpose — unlike a position, a title is not
    the same in French and English, and writing both from one box is how a
    site ends up with English text under a French heading.
    """
    d = a_project(item)
    title = one_line(title, "un nom")
    if not title:
        raise Refused("il faut un nom.")
    stem = "_index" if (d / "_index.md").exists() else "index"
    f = d / ("{}.md".format(stem) if lang in ("", "fr", None)
             else "{}.{}.md".format(stem, lang))
    if not f.exists():
        raise Refused("il n'y a pas encore de version {} pour celui-ci.".format(lang))
    before = f.read_text(encoding="utf-8")
    after = set_key(before, "title", title, rel(f))
    if after != before:
        atomic(f, after)
        record("retitle", [{"path": rel(f), "before": before}], [])
    return {"title": title, "lang": lang}


def set_alt(item: str, name: str, text: str) -> dict:
    """What a photograph shows, for somebody who cannot see it.

    `[extra.alt]` in the project's front matter, keyed by file name —
    which is the map page.html already reads. Nothing in the panel could
    write it, so every photograph on the site has `alt=""`: a screen
    reader is told there was nothing there. In a portfolio the
    photographs ARE the content.

    Written to EVERY language file, with the same words.

    ponytail: a description is language-dependent text and this writes
    one text for all of them. The alternative was two boxes per
    photograph — twenty-four for the gallery — and the likely outcome of
    that is none of them filled in. A translator can still override one
    by hand; the file is the source of truth and this only replaces the
    line it owns. The lever, if she ever wants it, is a language toggle
    over the whole pane rather than a box per language.
    """
    d = a_project(item)
    # ONE OF HERS, not any path that resolves inside content/ — the
    # same question place_shot asks. See remove_image.
    if name not in photographs_in(d):
        raise Refused("cette photo n'est pas là.")
    text = one_line(text, "une description")
    if len(text) > 300:
        raise Refused("une description tient en 300 caractères.")
    texts, wrote = [], 0
    # every file planned before any is written — see place()
    planned = []
    for f in language_files(d):
        before = f.read_text(encoding="utf-8")
        planned.append((f, before, set_alt_key(before, name, text, rel(f))))
    for f, before, after in planned:
        if after != before:
            texts.append({"path": rel(f), "before": before})
            atomic(f, after)
            wrote += 1
    if texts:
        record("set_alt", texts, [])
    return {"described": name, "files": wrote}


def drop_key(text: str, name: str) -> str:
    """Take one key out of the front matter, leaving every other byte.

    The inverse of set_key, and it exists because a FACE is one of
    three things and choosing one has to unchoose the others. Without
    this, picking a photograph left `icon = "…/folder.svg"` behind and
    the declared path won over the file — so the panel said photograph
    and the desk drew a folder.

    `[ \t]*` and not `\s*`: see set_key. `\n?` takes the line's own
    newline with it rather than leaving a blank one behind.
    """
    parts = frontmatter.parts(text)
    if len(parts) < 3:
        return text
    parts[1] = re.sub(r'^[ \t]*' + re.escape(name) + r'[ \t]*=.*$\n?',
                      "", parts[1], count=1, flags=re.M)
    return frontmatter.rejoin(parts)


def set_alt_key(text: str, file: str, value: str,
                where: str = "ce fichier") -> str:
    """One line inside `[extra.alt]` — a description, in quotes."""
    return set_map_key(text, file, '"{}"'.format(value) if value else "",
                       "extra.alt", where)


def set_map_key(text: str, file: str, value: str, table: str,
                where: str = "ce fichier") -> str:
    """One line inside a per-file table, leaving every other byte alone.

    `value` is TOML as it will be written — `"des mots"` with its quotes
    for a description, `3` for a rank — and empty means take the line
    out. The table (`extra.alt`, `extra.place`) is appended at the END
    of the front matter when it is not there, which is the only safe
    place for a TOML sub-table: any bare key written after it would
    silently belong to it instead of to `[extra]`.

    Two tables share this because they are the same knowledge — a line
    keyed by file name under a header — and the comments below were paid
    for once already.
    """
    parts = frontmatter.parts(text)
    if len(parts) < 3:
        raise Refused("{} n'a pas d'en-tête entre les +++ — c'est ce fichier"
                      " qu'il faut réparer.".format(where))
    fm = parts[1]
    line = '"{}" = {}'.format(toml_name(file), value)
    # `[ \t]*` for the same reason as set_key above. A key under
    # [extra.alt] always has its table header above it, so this one was
    # never first and never bit — which is luck, not design.
    here = re.compile(r'^[ \t]*"' + re.escape(toml_name(file)) + r'"[ \t]*=.*$',
                      re.M)
    # `[ \t]*$`, NOT `\s*$`. `\s` crosses lines, so this matched the
    # table header AND every blank line under it, and `block.end()`
    # landed past them — the insert below then put its line at the very
    # end of the header, where the closing fence is, and produced
    #
    #     "02.jpg" = "C"+++
    #
    # which is a file zola will not read. It needed a cleared entry
    # first to leave the blank line, so it hid behind a sequence rather
    # than a single call. Found by the gate in atomic(), the day the
    # gate learnt that a fence is a line of its own.
    block = re.search(r'^\[' + re.escape(table) + r'\][ \t]*$', fm, re.M)
    if block and here.search(fm):
        if value:
            fm = here.sub(line, fm, count=1)
        else:
            # THE LINE AND ITS NEWLINE. Substituting "" left the line
            # empty rather than gone, which is the blank line the bug
            # above needed.
            fm = re.sub(here.pattern + r'\n?', "", fm, count=1, flags=re.M)
    elif not value:
        pass                                  # nothing there to clear
    elif block:
        fm = fm[:block.end()] + "\n" + line + fm[block.end():]
    else:
        fm = fm.rstrip("\n") + "\n\n[" + table + "]\n" + line + "\n"
    parts[1] = fm
    return frontmatter.rejoin(parts)


def set_body(item: str, lang: str, body: str) -> dict:
    """The paragraph under the front matter, in one language.

    Only the part after the closing fence is replaced; the front matter is
    handed back untouched, comments and all.
    """
    d = a_project(item)
    stem = "_index" if (d / "_index.md").exists() else "index"
    f = d / ("{}.md".format(stem) if lang in ("", "fr", None)
             else "{}.{}.md".format(stem, lang))
    if not f.exists():
        raise Refused("il n'y a pas encore de version {} pour celui-ci"
                      " ({} n'existe pas).".format(lang, f.name))
    before = f.read_text(encoding="utf-8")
    parts = frontmatter.parts(before)
    if len(parts) < 3:
        # NAMING THE FILE. This said only "ce fichier n'a pas d'en-tête",
        # which reads as though the thing she had just selected were the
        # problem — the report it produced was "it cannot find the
        # _index.en.md". The file it means is the one to go and look at.
        raise Refused("{} n'a pas d'en-tête entre les +++ — c'est ce fichier"
                      " qu'il faut réparer.".format(rel(f)))
    after = "+++".join(parts[:2]) + "+++\n\n" + body.strip() + "\n"
    if after != before:
        atomic(f, after)
        record("set_body", [{"path": rel(f), "before": before}], [])
    return {"wrote": len(body)}


def _next_number(d: pathlib.Path) -> int:
    taken = []
    for f in d.iterdir():
        if f.is_file() and f.suffix.lower() in IMAGE and f.stem.isdigit():
            taken.append(int(f.stem))
    return (max(taken) + 1) if taken else 1


# ---------------------------------------------------------------------
# A PHOTOGRAPH BIGGER THAN ANY SCREEN
# ---------------------------------------------------------------------
# What she drops is a master off a camera: Bernardo's test file was
# 5000x3333 and thirteen megabytes. The site never serves more than
# 2400 of it — that is the ceiling the gallery's viewer, the desk's
# preview and now the canvas's second candidate all stop at — so the
# other 2600 pixels are carried by her repository, pushed to GitHub
# every time, published, and downloaded by nobody.
#
# Thirty of those is four hundred megabytes of git history for a
# portfolio of thirty photographs.
#
# 3200 ON THE LONGEST SIDE, not 2400, and the difference is for a
# portrait: the engine resizes by WIDTH, so a 3:2 picture standing up
# is only two thirds as wide as it is tall. Capping the long side at
# 3200 leaves 2133 across, which is as near the 2400 ask as one number
# can get without keeping pixels for the landscape case that nothing
# will ever read.
WEB_SIZE = 3200


def how_big(f: pathlib.Path) -> tuple:
    """(width, height) in pixels, read by macOS itself.

    `()` when nothing here can say, which is every machine that is not
    a Mac — CI included. The caller then leaves her file alone, which
    is the right answer for a tool whose whole job is her Mac.

    NOT `sips -g orientation`, WHICH LIES. It reports `<nil>` for a
    file that provably carries the tag — checked by hand on a JPEG
    with an EXIF block written for the purpose. The two dimensions it
    does report are right.
    """
    if sys.platform != "darwin" or not shutil.which("sips"):
        return ()
    r = subprocess.run(["sips", "-g", "pixelWidth", "-g", "pixelHeight", str(f)],
                       capture_output=True, text=True)
    got = re.findall(r"pixel(?:Width|Height):\s*(\d+)", r.stdout)
    return (int(got[0]), int(got[1])) if len(got) == 2 else ()


def web_sized(dest: pathlib.Path, ext: str) -> "pathlib.Path | None":
    """Resample a photograph nobody's screen can use. Her file is kept.

    Hands back where the original was put, or None if it was left
    alone. `sips` is macOS's own, so this adds no dependency to the
    three steps she has to follow — and on anything else it does
    nothing at all rather than pretending.

    FOUR THINGS IT WILL NOT DO, each one measured rather than assumed:

      a GIF             resampling one hands back a still, and the GIF
                        slot exists because she wants it to move
      upscale           `sips -Z` RESAMPLES UP as readily as down — a
                        400x200 file came back 3200x1600 — so the
                        measurement decides whether to call it at all.
                        TAKING THAT GUARD OUT CHANGES NOTHING
                        OBSERVABLE, which was worth knowing: the "only
                        if smaller" test below is what actually keeps an
                        inflated file off the page, because upscaling
                        always costs bytes. The measurement is there so
                        the work is not done in the first place
      make it heavier   a PNG came back 123KB from 40KB, because this
                        re-encodes without optimising. If the result
                        is not smaller it is thrown away and her file
                        stands
      lose her original it goes to the bin, like everything else this
                        panel takes away, and stays there as long as
                        the journal remembers the drop. The file she
                        dragged IN never moved: it is still wherever it
                        was on her disk, which is the copy that matters

    EXIF ORIENTATION SURVIVES. A JPEG carrying Orientation=6 comes out
    the other side still carrying it, so a photograph off a phone is
    oriented exactly as it was before — checked on a file with the tag
    written in by hand, because `sips -g orientation` cannot be used to
    check it.
    """
    if ext == ".gif":
        return None
    shape = how_big(dest)
    if not shape or max(shape) <= WEB_SIZE:
        return None
    small = dest.with_name(dest.name + ".studio-web")
    r = subprocess.run(["sips", "-Z", str(WEB_SIZE), "-s", "formatOptions", "85",
                        str(dest), "--out", str(small)],
                       capture_output=True, text=True)
    if r.returncode != 0 or not small.exists():
        small.unlink(missing_ok=True)
        return None
    if small.stat().st_size >= dest.stat().st_size:
        small.unlink()
        return None
    TRASH.mkdir(parents=True, exist_ok=True)
    bin_ = TRASH / str(int(time.time() * 1000))
    bin_.mkdir(exist_ok=True)
    kept = bin_ / dest.name
    shutil.move(str(dest), str(kept))
    os.replace(small, dest)
    return kept


def add_image(item: str, name: str, data: bytes) -> dict:
    d = a_project(item)
    ext = pathlib.Path(name).suffix.lower()
    if ext in VIDEO:
        raise Refused("c'est une vidéo — dépose-la sur « le film », pas sur les photos.")
    if ext not in IMAGE:
        raise Refused(unusable(ext, "une image"))
    if not data:
        raise Refused("ce fichier est vide.")
    must_really_be(name, data)
    # WHAT THIS THING IS decides what may go in it. Read from its own
    # front matter, never from its name — see TYPES.
    must_accept(d, "image")
    # A PHOTO IS A PHOTO. One image, and a second is refused rather
    # than quietly turning it into something else: an object that
    # changes type under her is how all of this went wrong.
    if kind_of(d) == "photo" and photographs_in(d):
        raise Refused("c'est une photo seule, et elle en a déjà une."
                      " Pour en montrer plusieurs, fais-en une page.")
    dest = d / "{:02d}{}".format(_next_number(d), ext)
    tmp = dest.with_name(dest.name + ".studio-tmp")
    tmp.write_bytes(data)
    os.replace(tmp, dest)
    # AFTER IT IS SAFELY HERS, and before the journal is written. Her
    # file is in the bin either way, so the worst this can do is
    # nothing — see web_sized.
    #
    # `Annuler` still means what it always did: the photograph goes
    # away. It does not put the master back in its place, because the
    # master was never on the page; it is in the bin, where she can
    # reach it.
    kept = web_sized(dest, ext)
    # AND THE MASTER GOES IN THE JOURNAL TOO, or it is destroyed by the
    # next thing she does. `forget_the_oldest` sweeps the bin against
    # what the journal NAMES — correctly, so a directory is only
    # removed once no entry can ask for it back — and the first version
    # of this kept the master in the bin without writing it down. The
    # `record` on the very next line swept it. It would have shipped as
    # "the original is in the bin" with the original gone; the case in
    # tools/studio/check.py caught it.
    #
    # Recorded as a creation rather than a move, so `Annuler` bins it
    # again instead of putting the master on the page — undoing a drop
    # means the photograph goes away, which is what it has always
    # meant. Her own file never moved from wherever she dragged it.
    moves = [{"from": "", "to": rel(dest)}]
    if kept is not None:
        moves.append({"from": "", "to": rel(kept)})
    record("add_image", [], moves)
    out = {"named": dest.name}
    if kept is not None:
        out["web"] = WEB_SIZE
        out["kept"] = rel(kept)
    return out


# What a new thing is called before she renames it, and what the engine
# will draw for it. The extension is not decoration: it is how a project
# with no photograph yet gets a face at all — see _icon.html.
# ---------------------------------------------------------------------
# WHAT A THING IS
# ---------------------------------------------------------------------
# Four types, chosen when she makes it, WRITTEN DOWN, and read from
# there for ever after. Nothing is ever inferred from a name or from
# what happens to be in the folder.
#
# That inference is the bug this replaces, and it was everywhere. The
# type she picked was used to append an extension to the TITLE and then
# thrown away:
#
#     title = name + NEW_KINDS[kind]["suffix"]     # "x" + ".mov"
#
# After that, three letters in a name she can rename were the only
# record of her choice. So `12 regards.pdf` had somewhere to drop a PDF
# and `logofolio` did not; renaming a thing changed what it WAS; and a
# page could not be told from a photograph except by counting files.
#
# THE RULES EACH TYPE CARRIES. A type is not a label — it is what may
# go in and what a click does, and anything else is refused with a
# sentence she can act on.
#
#   photo   one photograph. A photo is a photo: a second file is
#           refused, because silently becoming something else is how
#           this went wrong in the first place.
#   video   a film and its affiche. Its own mechanics, unchanged.
#   page    a title, her words, photographs and PDFs — as many as she
#           likes. `un document`, `une page` and `un dossier` were all
#           this, told apart only by their names.
#   folder  only on the main desktop, where it holds a desktop of its
#           own. Inside a desktop a folder picture is an ICON and
#           nothing more.
#
# THE NAME IS FREE FOREVER. She may call a page `something.pdf`.
TYPES = ("photo", "video", "page", "folder")

# What each type accepts, by the role a file plays rather than by its
# extension — `add_image`, `add_video`, `add_doc` each name their role.
ACCEPTS = {
    "photo":  ("image",),
    "video":  ("video", "poster"),
    "page":   ("image", "doc"),
    "folder": (),
}

# In her words, for a refusal that says what to do instead.
TYPE_IS = {
    "photo":  "une photo seule",
    "video":  "un film",
    "page":   "une page",
    "folder": "un dossier",
}

NEW_KINDS = {
    "photo": {"what": "une photo"},
    "video": {"what": "un film"},
    "page":  {"what": "une page"},
}


def _asked_in_order(d: pathlib.Path, stem: str) -> list:
    """Her language files, THE DEFAULT ONE FIRST.

    `sorted()` puts `index.en.md` before `index.md`, so the question
    "what is this thing?" was answered by the English file — and
    `template_of` the same way. Nothing writes the two apart today, so
    it is a hazard rather than a bug; the hazard is that a hand edit
    to one file silently changes what the panel believes, and the
    panel then refuses or permits on the strength of a translation.

    French is the site's default language and `index.md` is its file.
    See specs/the-audit.md, finding F6.
    """
    plain = d / (stem + ".md")
    rest = [f for f in sorted(d.glob(stem + "*.md")) if f != plain]
    return ([plain] if plain.is_file() else []) + rest


def kind_of(d: pathlib.Path) -> str:
    """What this thing IS, from its own front matter.

    `kind = "photo"` and so on, written at creation. Empty when the
    folder predates this — see tools/label-types.py, which wrote it
    into the eleven that did.
    """
    for f in _asked_in_order(d, "index") + _asked_in_order(d, "_index"):
        got = re.search(r'^\s*kind\s*=\s*"([^"]*)"',
                        frontmatter.header(f.read_text(encoding="utf-8",
                                                       errors="replace")),
                        re.M)
        if got:
            return got.group(1)
    return ""


def must_accept(d: pathlib.Path, role: str) -> None:
    """Refuse a file this thing cannot hold, and say what can."""
    kind = kind_of(d)
    if not kind:
        return                     # nothing declared: the old behaviour
    # A FOLDER THAT HOLDS PHOTOGRAPHS ITSELF is the one place
    # `ACCEPTS["folder"] = ()` is wrong — see holds_photographs.
    #
    # TWO OF THEM NOW: pellicules and travail sélectionné. The second
    # was a folder holding five projects, so selecting it offered her
    # no photographs at all and the only drop on it was the icon slot
    # — she dropped a picture meaning to add it to the page and set
    # the folder's face instead. See specs/the-canvas.md.
    if kind == "folder" and role == "image" and holds_photographs(d):
        return
    if role in ACCEPTS.get(kind, ()):
        return
    raise Refused("c'est {} — {} ne va pas là. {}".format(
        TYPE_IS.get(kind, kind),
        {"image": "une image", "video": "une vidéo",
         "doc": "un PDF", "poster": "une affiche"}.get(role, "ce fichier"),
        {"photo": "Une photo seule ne tient qu'une image :"
                  " fais-en une page.",
         "video": "Un film tient sa vidéo et son affiche :"
                  " fais-en une page.",
         "page":  "Une page tient des images et des PDF.",
         "folder": "Un dossier tient des choses, pas des fichiers."}
        .get(kind, "")))


def _free_folder(parent: pathlib.Path, wanted: str) -> pathlib.Path:
    """A folder name nobody is using, derived from what she typed."""
    base = re.sub(r"[^a-z0-9]+", "-", wanted.lower().strip()).strip("-") or "nouveau"
    name, n = base, 2
    while (parent / name).exists():
        name = "{}-{}".format(base, n)
        n += 1
    return parent / name


def _languages_of(parent: pathlib.Path, stem: str) -> list:
    """Make the new thing in exactly the languages its neighbours have.

    A project born in French only, on a site that is also in English, is a
    half-translated site by construction — and nothing would say so until
    somebody switched language and found the French.
    """
    out = set()
    for f in parent.rglob(stem + "*.md"):
        bits = f.name[len(stem):-3].strip(".")
        out.add(bits or "")
    if not out:
        out = {""}
    return sorted(out)


def template_of(d: pathlib.Path) -> str:
    """Which template renders this folder, from its own front matter.

    The fact that decides what a folder can show. It was read only to
    test for `gallery.html`, which left `page.html` — a folder that is
    a PAGE rather than a desk — indistinguishable from `section.html`,
    and both were given a wallpaper. See has_a_ground().
    """
    for f in _asked_in_order(d, "_index"):
        got = re.search(r'^\s*template\s*=\s*"([^"]*)"',
                        frontmatter.header(f.read_text(encoding="utf-8",
                                                       errors="replace")),
                        re.M)
        if got:
            return got.group(1)
    return ""


def is_gallery(d: pathlib.Path) -> bool:
    return template_of(d) == "gallery.html"


def is_canvas(d: pathlib.Path) -> bool:
    """travail sélectionné: photographs, each one placed by hand."""
    return template_of(d) == "selection.html"


ONLY_PHOTOGRAPHS = ("cette page ne montre que ses photos — ce que tu ranges"
                    " là ne s'afficherait nulle part.")


def holds_photographs(d: pathlib.Path) -> bool:
    """A FOLDER THAT HOLDS PHOTOGRAPHS ITSELF, rather than things.

    Two of them, both on the main desktop, both one of a kind, and
    they differ only in what their page does with the photographs:

        pellicules            a column flow — an order, no coordinates
        travail sélectionné   a canvas — a left, a top and a width each

    Read from the template, because that is still what says which
    sort a folder is. When their own edition is designed that moves
    to a written-down note like everything else.
    """
    return is_gallery(d) or is_canvas(d)


def drawn_as_an_icon(d: pathlib.Path) -> bool:
    """Is this thing drawn as an icon anywhere, with a name under it?

    A desk draws an icon for each thing on it. A FOLDER-PAGE does not —
    it renders a route, which since the client straightened it carries
    no links and no names, only photographs. And nothing draws an icon
    for the home desk at all: it is the root page, and no `data-vt=""`
    exists in the built site.

    So three things only mean something where this is true: the name
    under the icon, the face it wears, and its position on the desk.
    """
    if d.resolve() == CONTENT.resolve():
        return False                      # the home desk, drawn nowhere
    return has_a_ground(d.parent)


def has_a_ground(d: pathlib.Path) -> bool:
    """Does anything render a wallpaper for this folder?

    `section.html` is the only template that reads one, and
    `index.html` extends it. `gallery.html` and `page.html` extend
    base.html and read none at all.
    """
    return template_of(d) in ("section.html", "index.html")


def new_project(into: str, name: str, kind: str) -> dict:
    """A new project in a bureau: a folder, and one file per language.

    `kind` HAS NO DEFAULT, because the one it had was `"photos"` — not
    a kind. `NEW_KINDS` holds photo, video and page, so every caller
    that leaned on the default got "je ne connais pas ce genre de
    projet" and no project. The panel always sends one, which is why
    it was never seen; a default that cannot work is a signature that
    lies, and the next caller is the one it catches out. Found while
    writing the check for F4 — see specs/the-audit.md.
    """
    d = inside(into)
    if not any(d.glob("_index*.md")):
        raise Refused("un projet se range dans un bureau.")
    # A gallery renders its own photographs and nothing else: a project
    # put inside one would be built and never shown anywhere.
    if holds_photographs(d):
        raise Refused(ONLY_PHOTOGRAPHS)
    if kind not in NEW_KINDS:
        raise Refused("je ne connais pas ce genre de projet.")
    name = one_line(name, "un nom")
    if not name:
        raise Refused("donne-lui un nom, sans guillemets.")
    folder = _free_folder(d, name)
    folder.mkdir()
    # THE NAME IS HERS AND NOTHING ELSE. It used to get the type's
    # extension bolted on — `x` became `x.mov` — and that extension was
    # then the only record of what she had made.
    title = name
    moves = []
    for lang in _languages_of(d, "_index"):
        f = folder / ("index.md" if not lang else "index.{}.md".format(lang))
        # UNDER [extra]: Zola refuses an unknown key at the top level
        # of front matter, and everything of ours lives there already.
        atomic(f, '+++\ntitle = "{}"\n\n[extra]\nkind = "{}"\n+++\n\n\n'
               .format(title, kind))
        moves.append({"from": "", "to": rel(f)})
    moves.append({"from": "", "to": rel(folder)})
    record("new_project", [], moves)
    return {"made": rel(folder), "title": title, "kind": kind}


def _one_of_a_kind(display: str) -> str:
    """The folder on the main desktop already doing this job, or "".

    A gallery and a selection are one of a kind. Which is which is read
    from the TEMPLATE, because that is still the only thing that says
    so — see specs/the-four-types.md. When their own edition is
    designed this moves to a written-down note like everything else,
    and this function is the one place to change.
    """
    want = "gallery.html" if display == "gallery" else "selection.html"
    for child in sorted(CONTENT.iterdir()):
        if not child.is_dir() or not any(child.glob("_index*.md")):
            continue
        if template_of(child) == want:
            return child.name
    return ""


def new_bureau(into: str, name: str, display: str = "desk") -> dict:
    """A new bureau inside another one."""
    d = inside(into)
    if not any(d.glob("_index*.md")):
        raise Refused("un dossier se range dans un bureau.")
    if holds_photographs(d):
        raise Refused(ONLY_PHOTOGRAPHS)
    name = one_line(name, "un nom")
    if not name:
        raise Refused("donne-lui un nom, sans guillemets.")
    folder = _free_folder(d, name)
    folder.mkdir()
    # WHICH TEMPLATE, and it is decided by WHERE. A folder on the home
    # desk is a bureau: its own desk, its own wallpaper, its word in the
    # bandeau. A folder anywhere else is a piece of work and opens the
    # project page — title, description, photographs. Getting this wrong
    # builds perfectly and gives her a desk where she asked for a page.
    on_the_main_desk = d == CONTENT.resolve()
    # WHICH SORT OF FOLDER, on the main desktop only. All three hold
    # her work and differ in how they show it:
    #
    #   desk       icons on a wallpaper   — DA, graphic design
    #   gallery    the grid               — pellicules
    #   selection  three columns          — travail sélectionné
    #
    # The last two are ONE OF A KIND: at most one of each, and the test
    # is the sort rather than the name, so she may call a gallery
    # whatever she likes and still not get a second.
    #
    # This is what lets her clear the desktop and build it again. She
    # could delete pellicules and not put it back, which is worse than
    # not being able to delete it.
    if display not in ("desk", "gallery", "selection"):
        raise Refused("un dossier est un bureau, une galerie ou une sélection.")
    if not on_the_main_desk and display != "desk":
        raise Refused("une galerie et une sélection vivent sur la page"
                      " d'accueil, pas dans un bureau.")
    if on_the_main_desk and display != "desk":
        already = _one_of_a_kind(display)
        if already:
            raise Refused("il y a déjà {} : {}. Il n'en faut qu'une."
                          .format("une galerie" if display == "gallery"
                                  else "une sélection", already))
    template = ("gallery.html" if display == "gallery"
                else "selection.html" if display == "selection"
                else "section.html" if on_the_main_desk
                else "page.html")
    # AND WHAT IT IS, written down. On the main desktop a folder holds a
    # desktop; anywhere else it is a page, whatever picture she gives
    # its icon. Position decides, and then the file remembers — nothing
    # reads it back out of the name or the template again.
    kind = "folder" if on_the_main_desk else "page"
    moves = []
    for lang in _languages_of(d, "_index"):
        f = folder / ("_index.md" if not lang else "_index.{}.md".format(lang))
        atomic(f, '+++\ntitle = "{}"\ntemplate = "{}"\n\n[extra]\nkind = "{}"\n+++\n\n\n'
               .format(name, template, kind))
        moves.append({"from": "", "to": rel(f)})
    moves.append({"from": "", "to": rel(folder)})
    record("new_bureau", [], moves)
    return {"made": rel(folder), "kind": kind, "display": display}


def move(item: str, into: str) -> dict:
    """Put a thing in a different bureau.

    The folder moves whole, so every language file, every photograph and
    anything inside it travels together — which is the point. Doing this
    in the Finder means knowing that index.md and index.en.md are the same
    object, and that a bureau carries its children.

    Its url changes with it, because the url is where it sits. Anything
    anyone had bookmarked to the old one stops working, and nothing here
    can prevent that — the panel says so before it does it.
    """
    src = a_project(item)
    dst = inside(into)
    if not any(dst.glob("_index*.md")):
        raise Refused("ça se range dans un bureau.")
    if holds_photographs(dst):
        raise Refused(ONLY_PHOTOGRAPHS)
    if src == dst:
        raise Refused("il y est déjà.")
    if dst == src.parent:
        raise Refused("il y est déjà.")
    # a folder cannot be put inside itself, nor inside anything it contains
    try:
        dst.relative_to(src)
        raise Refused("un dossier ne peut pas être rangé dans lui-même.")
    except ValueError:
        pass
    dest = _free_folder(dst, src.name)
    os.replace(src, dest)
    record("move", [], [{"from": rel(src), "to": rel(dest)}])
    nudge(dest)                 # or zola keeps serving it where it was
    return {"moved": rel(dest)}


def throw_away(item: str) -> dict:
    """To the bin, whole, and nothing is unlinked.

    `Annuler` brings it back where it was, so this is a thing she can do
    without being sure — which is the only way a delete button belongs in
    a tool for somebody who is not a programmer.
    """
    d = a_project(item)
    if d == CONTENT.resolve():
        raise Refused("c'est le site entier.")
    TRASH.mkdir(parents=True, exist_ok=True)
    bin_ = TRASH / str(int(time.time() * 1000))
    bin_.mkdir(exist_ok=True)
    dest = bin_ / d.name
    parent = d.parent
    shutil.move(str(d), str(dest))
    record("throw_away", [], [{"from": rel(d), "to": rel(dest)}])
    # nothing inside it is left to nudge, so nudge the bureau it left
    nudge(parent)
    return {"binned": d.name}


def add_video(item: str, name: str, data: bytes) -> dict:
    """The film itself.

    A project holding a video IS a film, whatever its name says — that is
    the engine's rule, and it means dropping a video here changes what
    the thing does. One video: the engine takes the first it finds, so a
    second would sit there doing nothing. The one already present goes to
    the bin, which `Annuler` undoes.
    """
    d = a_project(item)
    ext = pathlib.Path(name).suffix.lower()
    if ext in IMAGE:
        raise Refused("c'est une image — dépose-la sur les photos, ou sur l'affiche.")
    if ext not in VIDEO:
        raise Refused(unusable(ext, "une vidéo (mp4, mov, webm, m4v)"))
    if not data:
        raise Refused("ce fichier est vide.")
    must_really_be(name, data)
    must_accept(d, "video")
    # the other half of the rule in add_doc: a film's icon opens the film
    # window, which never shows a dossier
    if any(f.suffix.lower() in DOC for f in d.iterdir() if f.is_file()):
        raise Refused("ce projet est un dossier PDF. Un film a besoin de son"
                      " propre projet.")
    moves = []
    for old in sorted(d.iterdir()):
        if old.is_file() and old.suffix.lower() in VIDEO:
            TRASH.mkdir(parents=True, exist_ok=True)
            bin_ = TRASH / str(int(time.time() * 1000))
            bin_.mkdir(exist_ok=True)
            shutil.move(str(old), str(bin_ / old.name))
            moves.append({"from": rel(old), "to": rel(bin_ / old.name)})
    dest = d / ("film" + ext)
    tmp = dest.with_name(dest.name + ".studio-tmp")
    tmp.write_bytes(data)
    os.replace(tmp, dest)
    moves.append({"from": "", "to": rel(dest)})
    made = first_frame(d, dest, moves)
    record("add_video", [], moves)
    return {"video": dest.name, "poster": made}


# WHAT QUICK LOOK CAN ACTUALLY READ. It draws the formats AVFoundation
# knows — the QuickTime family — and **hangs for ever on a valid vp9
# .webm**, measured and killed at two minutes. So webm is not offered to
# it at all: the deadline would catch the hang, but paying ten seconds on
# a file that was never going to work is not a cost worth charging her.
FRAMEABLE = {".mp4", ".m4v", ".mov"}

# Smaller than this is not a film we can take a frame from, and trying
# is how Quick Look gets handed something it will hang on.
FILM_FLOOR = 10_000
# And the same for a dossier. A PDF below this is not a document
# anybody wants a cover of.
DOC_FLOOR = 1_000
# A real film answers in a tenth of a second; this is only here so a
# broken one cannot hold the panel.
FRAME_DEADLINE = 10


def quick_look(film: pathlib.Path, out: pathlib.Path) -> bool:
    """One frame via Quick Look, or False — never a wait without end."""
    proc = subprocess.Popen(
        ["qlmanage", "-t", "-s", "1200", "-o", str(out), str(film)],
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        start_new_session=True)              # its own group, so we can kill it all
    try:
        proc.wait(timeout=FRAME_DEADLINE)
        return proc.returncode == 0
    except subprocess.TimeoutExpired:
        try:
            os.killpg(os.getpgid(proc.pid), signal.SIGKILL)
        except OSError:
            proc.kill()
        proc.wait(timeout=5)
        return False


def first_frame(d: pathlib.Path, film: pathlib.Path, moves: list) -> "str | None":
    """The film's own first frame, as its affiche.

    "How come the preview of a video is not the original image of the
    video?" — because nothing ever looked inside the file. A film with no
    affiche and no photograph beside it got a drawn film-strip icon, and
    the window showed a black rectangle until it was played.

    `qlmanage` is the Quick Look thumbnailer macOS already has — the same
    machinery that draws a frame in the Finder. No install, which is the
    whole point: preview.sh asks for zola and nothing else.

    Only when she has not chosen one herself. The convention is the
    extension: qlmanage writes PNG, so `poster.png` is ours and may be
    replaced when the film changes; anything else she dropped through
    `set_poster` is hers and is left alone.
    """
    hers = [f for f in sorted(d.iterdir())
            if f.is_file() and f.stem.lower() == "poster"
            and f.suffix.lower() != ".png"]
    if hers:
        return None
    if not shutil.which("qlmanage"):
        return None

    # OURS GOES FIRST, whether or not a new one can be drawn. It is the
    # frame of the film being replaced, so leaving it when the drawing
    # fails means the page shows one film and plays another — and that is
    # worse than showing no frame at all. A missing affiche is honest.
    for old_poster in sorted(d.iterdir()):
        if old_poster.is_file() and old_poster.stem.lower() == "poster" \
                and old_poster.suffix.lower() == ".png":
            TRASH.mkdir(parents=True, exist_ok=True)
            bin_ = TRASH / str(int(time.time() * 1000))
            bin_.mkdir(exist_ok=True)
            shutil.move(str(old_poster), str(bin_ / old_poster.name))
            moves.append({"from": rel(old_poster), "to": rel(bin_ / old_poster.name)})

    if film.suffix.lower() not in FRAMEABLE:
        return None
    # A real film is 0.09s through Quick Look. A TRUNCATED one hangs it
    # for ever — measured, killed at two minutes — and this runs while
    # the write lock is held, so a corrupt file would freeze the panel
    # rather than just fail to get a frame. Hence both guards below: a
    # size floor that skips anything too small to be video at all, and a
    # hard deadline that kills the whole process group, because qlmanage
    # delegates to helpers that outlive it.
    if len(film.read_bytes()[:FILM_FLOOR]) < FILM_FLOOR:
        return None
    out = d / "studio-frame"
    try:
        shutil.rmtree(out, ignore_errors=True)
        out.mkdir()
        if not quick_look(film, out):
            return None
        drawn = [f for f in out.iterdir() if f.suffix.lower() == ".png"]
        if not drawn:
            return None
        dest = d / "poster.png"
        os.replace(str(drawn[0]), str(dest))
        moves.append({"from": "", "to": rel(dest)})
        return dest.name
    except (OSError, subprocess.SubprocessError):
        return None
    finally:
        shutil.rmtree(out, ignore_errors=True)


# What turns a dossier into something the site can show. Poppler, via
# Homebrew — the same shape as ffmpeg for the gif tool: not part of her
# three-step path, so when it is missing she is told the one line that
# fixes it rather than shown a failure.
PAGE_DPI = 150


def have_pdftoppm() -> bool:
    """Is the one thing a dossier needs installed?"""
    return shutil.which("pdftoppm") is not None


def pages_of(data: bytes, work: pathlib.Path) -> list:
    """Every page of the dossier, as photographs.

    THE DOSSIER IS ITS PAGES. Three earlier attempts put a PDF READER
    on the page — a framed one, a frameless one, then a cover that
    opened the browser's viewer full screen — and each was a window
    from somewhere else inside her page. What she asked for, and what
    her own other site does: *the pdf displays on scroll on front
    without the pdf reader, and even in firefox.*

    A browser cannot show a PDF without its viewer. So the PDF stops
    being what the page shows: its pages are rasterised here, once,
    when she drops it, and the page shows them exactly as it shows any
    photograph — full width, one after another, scrolling. No reader,
    no chrome, no dialog, and the same in every browser because they
    are pictures.

    It also collapses the last special case: every second-class object
    is a white page with a title and a column of pictures.

    WHY NOT A MACOS BUILT-IN. `sips` renders page one at 72dpi and
    stops; `cupsfilter` produced an empty file. Quick Look gives one
    thumbnail, which is what the cover was. `pdftoppm` is the only one
    that hands back every page, and it is one `brew install poppler`.

    Written as `page-01.png`, `page-02.png` … A RESERVED PREFIX, not
    ordinary photograph names: the pages are not her photographs, they
    are what the dossier's own full-screen view scrolls through, and
    the page itself shows ONE miniature for the whole dossier. Named
    `01.png` they took the place of her pictures and `add_doc` had to
    refuse a project that already had some.

    The test everywhere is `stem | split(pat="-") | first == "page"`,
    which costs one short expression and no new machinery. Her own
    drops are numbered by `add_image` and never carry a dash.
    """
    # OUTSIDE HER FOLDER, and this matters twice.
    #
    # It drew into the project under `draw-*.png` and deleted whatever
    # `draw-*.png` it found there first — the ONE unlink in a design
    # whose rule is that nothing is deleted, only binned. A file of
    # hers with that name was gone for good.
    #
    # And it drew AFTER the old dossier had been binned, so a PDF
    # poppler cannot read raised here with her previous document
    # already in the bin and no journal entry naming it. See the rule
    # in add_doc.
    #
    # Rendering into a temporary directory makes both go away: her
    # folder is untouched until there are pages to put in it, and
    # leftovers cannot collide with anything of hers because they are
    # not in her folder.
    # FROM THE BYTES, THROUGH A PIPE. pdftoppm reads `-` as standard
    # input, so the document she just handed over never becomes a file
    # until it is going to stay — and `verbs.atomic()` remains the only
    # thing in this module that writes one. The check
    # `every write goes through the gate` is what noticed the temp
    # file the first version of this used.
    out = subprocess.run(
        ["pdftoppm", "-r", str(PAGE_DPI), "-png", "-", str(work / "draw")],
        input=data, capture_output=True, timeout=120)
    if out.returncode != 0:
        said = (out.stderr or b"").decode("utf-8", "replace").strip()
        raise Refused("je n'ai pas pu lire les pages de ce PDF : "
                      + (said[-200:] or "pdftoppm a refusé."))
    drawn = sorted(work.glob("draw-*.png"))
    if not drawn:
        raise Refused("ce PDF n'a aucune page à montrer.")
    # NAMED HERE, MOVED BY THE CALLER. It used to put them straight
    # into her folder, which is why a PDF that could not be read left
    # her previous dossier binned and the new pages half-made.
    pages = []
    for i, f in enumerate(drawn, start=1):
        named = work / "page-{:02d}.png".format(i)
        f.rename(named)
        pages.append(named)
    return pages


def add_doc(item: str, name: str, data: bytes) -> dict:
    """The dossier itself — a PDF, shown in the project's own page.

    One per project: the engine shows the first one it finds, so a second
    would sit in the folder doing nothing. The one already there goes to
    the bin, which `Annuler` brings back.

    ponytail: the bin-then-write below is the sixth copy of the same ten
    lines (add_video, set_poster, set_icon, set_about, set_wallpaper). The
    lever is one `_replace(d, predicate, dest, data)` helper, worth
    pulling the day a seventh wants it — not on a branch about PDFs.
    """
    d = a_project(item)
    ext = pathlib.Path(name).suffix.lower()
    if ext in IMAGE:
        raise Refused("c'est une image — dépose-la sur les photos.")
    if ext in VIDEO:
        raise Refused("c'est une vidéo — dépose-la sur le film.")
    if ext not in DOC:
        raise Refused(unusable(ext, "un PDF"))
    if not data:
        raise Refused("ce fichier est vide.")
    must_really_be(name, data)
    must_accept(d, "doc")
    # A project holding a video IS a film, and its icon opens the film
    # window — which never shows a dossier. The PDF would be built,
    # copied, and reachable from nowhere.
    if any(f.suffix.lower() in VIDEO for f in d.iterdir() if f.is_file()):
        raise Refused("ce projet est un film. Un dossier PDF a besoin de sa"
                      " propre page — fais-en un projet à part.")
    # HER PHOTOGRAPHS ARE SAFE, so this no longer refuses a project
    # that has some: the pages are `page-NN.png` and she drops `01.jpg`.
    # A dossier and photographs sit on one page as miniatures together.
    if not have_pdftoppm():
        raise Refused("il me manque poppler, qui lit les pages d'un PDF."
                      " Dans le Terminal : brew install poppler")
    # NOTHING IRREVERSIBLE UNTIL NOTHING CAN REFUSE.
    #
    # This binned the old dossier and its pages, wrote the new file,
    # and only THEN rasterised — and `pages_of` raises on a PDF poppler
    # cannot read. So a corrupt drop answered "je n'ai pas pu lire les
    # pages", and left her previous document in the bin with NO journal
    # entry naming it: `record()` is the last line and never ran.
    # Annuler could not bring it back. Proven on a copy of the real
    # tree — see specs/the-audit.md, finding F2.
    #
    # So the pages are drawn FIRST, into a temporary directory, from
    # the bytes she just handed over. Everything that can refuse has
    # refused by the time anything of hers moves.
    work = pathlib.Path(tempfile.mkdtemp(prefix="studio-doc-"))
    moves = []
    try:
        pages = pages_of(data, work)
    except BaseException:
        shutil.rmtree(work, ignore_errors=True)
        raise
    # ---- from here nothing else can refuse ---------------------------
    # THE OLD PAGES GO WITH THE OLD DOSSIER. Without this a second PDF
    # left the first one's pages behind, and the miniature would open a
    # document that was no longer there.
    for old in sorted(d.iterdir()):
        if old.is_file() and old.suffix.lower() == ".png" \
                and old.stem.lower().split("-")[0] == "page":
            TRASH.mkdir(parents=True, exist_ok=True)
            bin_ = TRASH / str(int(time.time() * 1000))
            bin_.mkdir(exist_ok=True)
            shutil.move(str(old), str(bin_ / old.name))
            moves.append({"from": rel(old), "to": rel(bin_ / old.name)})
    for old in sorted(d.iterdir()):
        if old.is_file() and old.suffix.lower() in DOC:
            TRASH.mkdir(parents=True, exist_ok=True)
            bin_ = TRASH / str(int(time.time() * 1000))
            bin_.mkdir(exist_ok=True)
            shutil.move(str(old), str(bin_ / old.name))
            moves.append({"from": rel(old), "to": rel(bin_ / old.name)})
    dest = d / ("dossier" + ext)
    tmp = dest.with_name(dest.name + ".studio-tmp")
    tmp.write_bytes(data)
    os.replace(tmp, dest)
    moves.append({"from": "", "to": rel(dest)})
    made = []
    for i, page in enumerate(pages, start=1):
        into = d / page.name
        shutil.move(str(page), str(into))
        moves.append({"from": "", "to": rel(into)})
        made.append(into.name)
    shutil.rmtree(work, ignore_errors=True)
    record("add_doc", [], moves)
    return {"doc": dest.name, "pages": made}


def set_poster(item: str, name: str, data: bytes) -> dict:
    """The still shown before a film is played.

    `poster.<ext>` beside it, which the engine reads and which is never
    counted among the project's photographs — so this does not quietly
    add a picture to the page.
    """
    d = a_project(item)
    ext = pathlib.Path(name).suffix.lower()
    if ext in VIDEO:
        raise Refused("une affiche est une image, pas une vidéo.")
    if ext not in IMAGE:
        raise Refused(unusable(ext, "une image"))
    if not data:
        raise Refused("ce fichier est vide.")
    must_really_be(name, data)
    must_accept(d, "poster")
    moves = []
    for old in sorted(d.iterdir()):
        if old.is_file() and old.stem.lower() == "poster":
            TRASH.mkdir(parents=True, exist_ok=True)
            bin_ = TRASH / str(int(time.time() * 1000))
            bin_.mkdir(exist_ok=True)
            shutil.move(str(old), str(bin_ / old.name))
            moves.append({"from": rel(old), "to": rel(bin_ / old.name)})
    dest = d / ("poster" + ext)
    tmp = dest.with_name(dest.name + ".studio-tmp")
    tmp.write_bytes(data)
    os.replace(tmp, dest)
    moves.append({"from": "", "to": rel(dest)})
    record("set_poster", [], moves)
    return {"poster": dest.name}


def set_icon(item: str, name: str, data: bytes, as_: str = "") -> dict:
    """What this thing LOOKS like on the desk.

    Written as `icon.<ext>` beside its content file, which is the
    engine's own rule and the only one that works for a bureau — a
    bureau has no photographs to take a face from, so until now its
    appearance could not be changed from the panel at all.

    A picture called icon is never shown among a project's photographs,
    so this does not quietly add one to the page.
    """
    d = a_project(item)
    # AN ICON IS A FACE ON A DESK, so there has to be a desk showing it.
    # The home desk is drawn nowhere, and a thing inside a folder-page
    # is a photograph on a route rather than an icon — both took a file
    # called `icon.*` that no page ever reads.
    if not drawn_as_an_icon(d):
        raise Refused("rien ne dessine d'icône pour cette chose :"
                      " une image d'icône ne s'y verrait pas.")
    ext = pathlib.Path(name).suffix.lower()
    if ext in VIDEO:
        raise Refused("une icône est une image fixe, pas une vidéo.")
    if ext not in IMAGE and ext != ".svg":
        raise Refused(unusable(ext, "une image"))
    if not data:
        raise Refused("ce fichier est vide.")
    must_really_be(name, data)
    # WHICH OF THE THREE SLOTS this fills — and for a file she DROPS,
    # only she knows. A drawing of a folder and a photograph of a
    # folder are the same bytes; the difference is what she meant.
    #
    # So the slot she dropped it on is carried in, and written down.
    # The format still decides when nothing says otherwise: a GIF
    # moves on the desk and a photograph does not.
    #
    # THIS IS THE REGRESSION IT FIXES. Before the slots existed, any
    # image she dropped became the icon — including a folder she had
    # drawn herself. Three slots turned that into "une photo", which
    # mislabelled her own drawing, and for a FOLDER on the main
    # desktop there was no way to say "this is my folder picture".
    slot = as_ or ("gif" if ext == ".gif" else "photo")
    if slot not in ("folder", "photo", "gif"):
        raise Refused("une icône est un dossier, une photo ou un GIF.")
    if slot == "gif" and ext != ".gif":
        raise Refused("ce n'est pas un GIF — dépose-le sur « une photo ».")
    moves, texts = [], []
    # AND THE OTHER TWO ARE UNCHOSEN. Without this a declared
    # `icon = "…/folder.svg"` stayed in the front matter, and
    # _icon.html gives a colocated file precedence — so the panel
    # showed the photograph she had just dropped while the desk went on
    # drawing the folder.
    #
    # AND WHICH SLOT IT IS goes into the same plan — her choice, not a
    # guess from the bytes, and the one step here that can refuse. It
    # happens before her old face is touched. See _face_plan.
    faces, plan = _face_plan(d, lambda text, where: set_key(
        text, "face", slot, where))
    _apply_face(faces, plan, moves, texts)
    dest = d / ("icon" + ext)
    tmp = dest.with_name(dest.name + ".studio-tmp")
    tmp.write_bytes(data)
    os.replace(tmp, dest)
    moves.append({"from": "", "to": rel(dest)})
    record("set_icon", texts, moves)
    return {"icon": dest.name, "face": slot}


# The drawn folder pictures she may choose between. Ours, hand-drawn,
# in static/img/icons — see NOTICE: nothing here comes from anybody's
# icon pack.
DRAWN_FOLDERS = ("folder", "folder-olive", "folder-rust", "folder-slate")


def _face_plan(d: pathlib.Path, then=None) -> tuple:
    """What taking a face off WOULD do, worked out before anything is.

    A FACE IS ONE OF THREE THINGS and choosing one has to unchoose the
    others, or the precedence in _icon.html decides instead of her: a
    colocated `icon.*` beats a declared path, which beats the default.
    So a photograph dropped on a thing that already declared a folder
    looked chosen in the panel and was not drawn on the desk.

    NOTHING IRREVERSIBLE UNTIL NOTHING CAN REFUSE. This used to bin the
    old `icon.*` and rewrite the front matter as it went, and the verb
    that called it then wrote the `face` key — which RAISES if a
    language file has no header. So dropping an icon on a project whose
    `index.en.md` somebody had broken reported a refusal, changed the
    icon on disk anyway, and recorded nothing: `undo` answered *il n'y
    a rien à annuler*. Proven on a copy of the real tree — see
    specs/the-audit.md, finding F1.

    `then` is what the caller wants written on top of the cleared text,
    so the step that can refuse happens HERE, while the plan is still
    only a plan. The caller applies what comes back, in order, with
    nothing left that can fail.
    """
    faces = [f for f in sorted(d.iterdir())
             if f.is_file() and f.stem.lower() == "icon"]
    plan = []
    for f in language_files(d):
        before = f.read_text(encoding="utf-8")
        # `face` goes with `icon`: it is the note saying which slot the
        # face came from, and a note about a face that is gone is worse
        # than none.
        after = drop_key(drop_key(before, "icon"), "face")
        if then is not None:
            after = then(after, rel(f))       # may raise — that is the point
        plan.append((f, before, after))
    return faces, plan


def _apply_face(faces: list, plan: list, moves: list, texts: list) -> None:
    """The plan, carried out. Nothing here is allowed to refuse."""
    for old in faces:
        TRASH.mkdir(parents=True, exist_ok=True)
        bin_ = TRASH / str(int(time.time() * 1000))
        bin_.mkdir(exist_ok=True)
        shutil.move(str(old), str(bin_ / old.name))
        moves.append({"from": rel(old), "to": rel(bin_ / old.name)})
    for f, before, after in plan:
        if after != before:
            texts.append({"path": rel(f), "before": before})
            atomic(f, after)


def set_face(item: str, how: str, which: str = "folder") -> dict:
    """Give a thing one of our drawn folder pictures as its face.

    Three slots, and only one of them can hold the face:

        un dossier   one of our drawn pictures — this verb
                     or one she drew herself   — set_icon with "folder"
        une photo    a file she drops          — set_icon
        un GIF       a file she drops          — set_icon

    THERE WAS AN "AUCUN DES TROIS", and it is gone. For a folder it was
    meaningless — the fallback for a folder IS one of these drawings,
    so the button said "stop choosing a drawing" and handed back a
    drawing. For a page it meant "revert to the first photograph",
    which is a state rather than an absence, and labelling it by
    negation made her work out what it did.
    """
    d = a_project(item)
    if not drawn_as_an_icon(d):
        raise Refused("rien ne dessine d'icône pour cette chose :"
                      " une image d'icône ne s'y verrait pas.")
    if how != "folder":
        raise Refused("une icône est un dossier, une photo ou un GIF.")
    if how == "folder" and which not in DRAWN_FOLDERS:
        raise Refused("je ne connais pas ce dessin de dossier.")
    moves, texts = [], []
    path = "img/icons/{}.svg".format(which)
    faces, plan = _face_plan(d, lambda text, where: set_key(
        set_key(text, "icon", path, where), "face", "folder", where))
    _apply_face(faces, plan, moves, texts)
    if moves or texts:
        record("set_face", texts, moves)
    return {"face": "folder", "which": which}


# ---------------------------------------------------------------------
# THE TYPEFACE
# ---------------------------------------------------------------------
# A font she found somewhere and downloaded, and the ones we ship.
#
# WHAT A BROWSER WILL ACTUALLY USE. These are the five signatures a
# font file can begin with, and between them they cover everything she
# can download — Google Fonts hands out `.ttf`, a foundry usually
# `.otf`, and `.woff2` is what a site would normally serve.
#
# The extension is not the test. A `.ttf` renamed `.woff2` is refused
# here rather than quietly declared with the wrong `format()`, which
# in a browser is a page with no type on it at all.
FONT_BYTES = {
    b"wOF2": ("woff2", "woff2"),
    b"wOFF": ("woff", "woff"),
    b"\x00\x01\x00\x00": ("ttf", "truetype"),
    b"true": ("ttf", "truetype"),
    b"OTTO": ("otf", "opentype"),
}

# A collection holds several faces in one file and CSS cannot say which
# one it means, so it is refused with the thing to do instead.
FONT_COLLECTION = b"ttcf"

# Ours, and they are shipped rather than fetched: the site's policy is
# `default-src 'self'` and the repository's law is no runtime
# dependency on the front end. A typeface from a CDN is both.
OURS = ("inter-tight",)

# Bigger than this is not a webfont, it is a mistake — a whole family
# in one file, or a .zip she renamed. The largest single face anybody
# serves is about a megabyte.
FONT_CEILING = 4 * 1024 * 1024


def font_kind(data: bytes) -> tuple:
    """(extension, the CSS `format()` word) for these bytes, or ()."""
    if data[:4] == FONT_COLLECTION:
        raise Refused("ce fichier contient plusieurs polices à la fois"
                      " (.ttc). Prends un seul fichier .ttf, .otf ou"
                      " .woff2.")
    for sig, pair in FONT_BYTES.items():
        if data[:len(sig)] == sig:
            return pair
    return ()


def set_typeface(which: str) -> dict:
    """Which typeface the whole site is set in.

    One value, read by base.html, and every rule in the stylesheet
    points at a role rather than at a font — see the TYPE SYSTEM block
    at the top of site.css. So this is the only thing that changes.
    """
    if which != "custom" and which not in OURS:
        raise Refused("je ne connais pas cette police.")
    if which == "custom" and not _her_font():
        raise Refused("il n'y a pas encore de police à toi — dépose un"
                      " fichier .woff2, .ttf ou .otf.")
    before = CONFIG.read_text(encoding="utf-8")
    after = _config_key(before, "typeface", which)
    if after != before:
        record("set_typeface", [{"path": rel(CONFIG), "before": before}], [])
        atomic(CONFIG, after)
    return {"typeface": which}


def _her_font() -> str:
    """The font file she dropped, or "". One at a time, by design."""
    here = ROOT / "static" / "fonts" / "custom"
    if not here.is_dir():
        return ""
    got = [f.name for f in sorted(here.iterdir())
           if f.is_file() and not f.name.startswith(".")]
    return got[0] if got else ""


def add_typeface(name: str, data: bytes) -> dict:
    """A font SHE found and downloaded, taken as it comes.

    THE POINT OF THIS VERB. The list we ship is four names; the web has
    thousands, and the answer to "the panel does not have the one I
    want" cannot be "ask Bernardo". She downloads a file and drops it
    in.

    Taken AS IT COMES rather than converted. A `.ttf` from Google
    Fonts is two or three times the size of the `.woff2` the same face
    would make, and converting needs a tool that is not on her machine
    and would have to be installed — against a path that is three
    steps and stays three steps. The bytes are the cost of her
    choosing freely, and a portfolio can afford them.
    """
    if not data:
        raise Refused("ce fichier est vide.")
    if len(data) > FONT_CEILING:
        raise Refused("ce fichier est très lourd pour une police"
                      " — prends la version .woff2 si elle existe.")
    kind = font_kind(data)
    if not kind:
        raise Refused("ce n'est pas une police. Il faut un fichier"
                      " .woff2, .woff, .ttf ou .otf.")
    ext, _fmt = kind
    # OUTSIDE content/, and deliberately. A typeface is not her work —
    # it is how the site is set — so it belongs beside the ones we
    # ship. `set_identity` is the other verb that leaves content/, for
    # the same reason: the two words in the bandeau are not content
    # either. Everything else in this module is refused by inside().
    here = ROOT / "static" / "fonts" / "custom"
    here.mkdir(parents=True, exist_ok=True)
    moves = []
    for old in sorted(here.iterdir()):
        if old.is_file():
            TRASH.mkdir(parents=True, exist_ok=True)
            bin_ = TRASH / str(int(time.time() * 1000))
            bin_.mkdir(exist_ok=True)
            shutil.move(str(old), str(bin_ / old.name))
            moves.append({"from": rel(old), "to": rel(bin_ / old.name)})
    dest = here / ("face." + ext)
    tmp = dest.with_name(dest.name + ".studio-tmp")
    tmp.write_bytes(data)
    os.replace(tmp, dest)
    moves.append({"from": "", "to": rel(dest)})
    # THE NAME GOES IN THE CONFIG TOO. Tera cannot look in a folder,
    # and the `format()` word the browser needs depends on the
    # extension she happened to download — so base.html reads the name
    # from here rather than guessing at a file.
    before = CONFIG.read_text(encoding="utf-8")
    after = _config_key(_config_key(before, "typeface", "custom"),
                        "typeface_file", dest.name)
    texts = []
    if after != before:
        texts.append({"path": rel(CONFIG), "before": before})
        atomic(CONFIG, after)
    record("add_typeface", texts, moves)
    return {"typeface": "custom", "file": dest.name}


def _config_key(text: str, key: str, value: str) -> str:
    """One key under [extra] in config.toml, surgically.

    config.toml is four hundred lines of comments explaining itself —
    see set_identity, which edits it the same way and for the same
    reason.
    """
    block = re.search(r'^\[extra\][ \t]*$', text, re.M)
    if block is None:
        raise Refused("config.toml n'a pas de bloc [extra].")
    line = re.compile(r'^[ \t]*' + re.escape(key) + r'[ \t]*=.*$', re.M)
    if line.search(text):
        return line.sub('{} = "{}"'.format(key, value), text, count=1)
    return (text[:block.end()] + '\n{} = "{}"'.format(key, value)
            + text[block.end():])


def set_identity(owner: str, studio: str) -> dict:
    """The two words in the top bar. The only verb that leaves content/.

    They are not content — they are the site's identity, and they live in
    `config.toml` under `[extra.demo]` and `[extra.real]`, one of which is
    chosen by `live`. Written to WHICHEVER ONE IS IN USE, because writing
    to the other would be a change she cannot see, and the next person to
    flip `live` inherits it without knowing.

    Surgical, inside that block only, for the usual reason: config.toml is
    four hundred lines of comments explaining itself.
    """
    owner, studio = owner.strip(), studio.strip()
    if not studio:
        raise Refused("le nom du studio ne peut pas être vide.")
    if len(owner) > 60 or len(studio) > 60:
        raise Refused("c'est trop long pour le bandeau — 60 caractères au plus.")
    if "\n" in owner or "\n" in studio or '"' in owner or '"' in studio:
        raise Refused("pas de guillemets ni de retour à la ligne ici.")
    text = CONFIG.read_text(encoding="utf-8")
    which = "real" if re.search(r'^\s*live\s*=\s*true', text, re.M) else "demo"
    block = re.search(r'^\[extra\.' + which + r'\]\s*$(.*?)(?=^\[|\Z)',
                      text, re.M | re.S)
    if block is None:
        raise Refused("config.toml n'a pas de bloc [extra.{}].".format(which))
    body = block.group(1)
    fixed = body
    for key, value in (("owner", owner), ("studio", studio)):
        line = re.compile(r'^(\s*' + key + r'\s*=\s*)".*"', re.M)
        if not line.search(fixed):
            raise Refused("config.toml n'a pas de ligne {} ici.".format(key))
        fixed = line.sub(lambda m: m.group(1) + '"' + value + '"', fixed, count=1)
    whole = text[:block.start(1)] + fixed + text[block.end(1):]
    record("set_identity", [{"path": rel(CONFIG), "before": text}], [])
    atomic(CONFIG, whole)
    return {"owner": owner, "studio": studio, "block": which}


def set_about(item: str, name: str, data: bytes) -> dict:
    """The portrait in `about me.txt`.

    `about.<ext>` beside the home desk's `_index.md`. Only there: the
    about window is built on the home page and nowhere else, so offering
    it on another bureau would be offering something that is never shown.
    """
    d = inside(item)
    if d.resolve() != CONTENT.resolve():
        raise Refused("la présentation est sur la page d'accueil.")
    ext = pathlib.Path(name).suffix.lower()
    if ext in VIDEO:
        raise Refused("une présentation montre une image fixe, pas une vidéo.")
    if ext not in IMAGE:
        raise Refused(unusable(ext, "une image"))
    if not data:
        raise Refused("ce fichier est vide.")
    must_really_be(name, data)
    moves = []
    for old in sorted(d.iterdir()):
        if old.is_file() and old.stem.lower() == "about":
            TRASH.mkdir(parents=True, exist_ok=True)
            bin_ = TRASH / str(int(time.time() * 1000))
            bin_.mkdir(exist_ok=True)
            shutil.move(str(old), str(bin_ / old.name))
            moves.append({"from": rel(old), "to": rel(bin_ / old.name)})
    dest = d / ("about" + ext)
    tmp = dest.with_name(dest.name + ".studio-tmp")
    tmp.write_bytes(data)
    os.replace(tmp, dest)
    moves.append({"from": "", "to": rel(dest)})
    record("set_about", [], moves)
    return {"about": dest.name}


def set_wallpaper(item: str, name: str, data: bytes) -> dict:
    """The photograph behind a bureau.

    Dropped in as `wallpaper.<ext>` beside the `_index.md`, which is the
    convention the engine already reads — one file serving every
    language, and a sub-bureau inheriting it unless it has its own. Any
    wallpaper already there goes to the bin first, so two of them cannot
    sit in one folder arguing about which is the ground.
    """
    d = inside(item)
    if not any(d.glob("_index*.md")):
        raise Refused("seul un bureau a un fond d'écran.")
    # The panel already hides this box on a gallery and look.py calls a
    # declared one a line that does nothing — but the VERB took it, so
    # the rule lived in the interface and not in the thing that decides.
    # The README says the server decides; now it does.
    if is_gallery(d):
        raise Refused("une galerie est une chambre noire : elle n'a pas de"
                      " fond d'écran, ses photos sont le fond.")
    # AND A FOLDER THAT IS A PAGE. The two tests above both pass for
    # one: it has an `_index.md` and it is not a gallery. So
    # `travail sélectionné`, `maison cosette`, `Atelier Mirabelle` and
    # `Logofolio` all took a wallpaper, wrote it into her folder, and
    # rendered nothing — `page.html` reads no wallpaper at all.
    #
    # The gallery clause above was the same rule discovered once and
    # written as an exception. This is the rule.
    if not has_a_ground(d):
        raise Refused("ce dossier a sa propre page, pas un bureau :"
                      " un fond d'écran ne s'y afficherait pas.")
    ext = pathlib.Path(name).suffix.lower()
    if ext in VIDEO:
        raise Refused("un fond d'écran est une image fixe, pas une vidéo.")
    if ext not in IMAGE:
        raise Refused(unusable(ext, "une image"))
    if not data:
        raise Refused("ce fichier est vide.")
    must_really_be(name, data)
    moves = []
    for old in sorted(d.iterdir()):
        if old.is_file() and old.stem.lower() == "wallpaper":
            TRASH.mkdir(parents=True, exist_ok=True)
            bin_ = TRASH / str(int(time.time() * 1000))
            bin_.mkdir(exist_ok=True)
            shutil.move(str(old), str(bin_ / old.name))
            moves.append({"from": rel(old), "to": rel(bin_ / old.name)})
    dest = d / ("wallpaper" + ext)
    tmp = dest.with_name(dest.name + ".studio-tmp")
    tmp.write_bytes(data)
    os.replace(tmp, dest)
    moves.append({"from": "", "to": rel(dest)})
    # AND A WALLPAPER IS MADE WEB-SIZED TOO, like a photograph.
    #
    # #189 taught `add_image` this and stopped there, so the one image
    # on the site that covers the WHOLE SCREEN was the one nothing
    # measured. The client dropped a wallpaper on her home desk and it
    # went into her repository at **53 MB** — fifty-three — where it
    # stays in the history for ever. The page itself was fine, which is
    # what made it invisible: `section.html` serves a 2000px webp and
    # `prune.py` drops the original from the deploy, so nothing on the
    # site was slow and nothing was wrong except the repository she has
    # to live with.
    #
    # Same ceiling, same reasons, same bin for the master — see
    # web_sized, which also leaves a GIF alone and refuses to hand back
    # anything heavier than it was given.
    kept = web_sized(dest, ext)
    if kept is not None:
        moves.append({"from": "", "to": rel(kept)})
    record("set_wallpaper", [], moves)
    out = {"wallpaper": dest.name}
    if kept is not None:
        out["web"] = WEB_SIZE
        out["kept"] = rel(kept)
    return out


def tidy_shots(item: str) -> dict:
    """Pull her composition up to the top of the page, and forget the
    photographs that are no longer there.

    WHY THIS EXISTS. The canvas is flush at the BOTTOM — the page is
    exactly as tall as its lowest picture — and loose at the top. Delete
    the photographs from the upper half of a composition and their space
    stays behind: Bernardo kept the last of eight and had **246 of empty
    page** above it, close to four thousand pixels of white at a normal
    window, before anything at all.

    WHY IT IS A BUTTON AND NOT AUTOMATIC. Closing the gap on every
    render would mean the top of the page always follows the topmost
    photograph — and then dragging that photograph down does nothing
    visible until it collides with the next one. A dead gesture is
    worse than a gap she can see, and this repository has fixed enough
    of them. Closing it when a photograph is REMOVED is worse still:
    her composition has two pictures sharing a vertical band, so
    shifting everything below a deletion up by its height can push one
    picture into another.

    So: she presses it, one shift, undoable.

    AND IT CLEARS WHAT IS GONE. `[extra.shot]` keeps the entry of every
    photograph ever placed, and those entries are why the gap could not
    even be MEASURED from the table — the deleted `01.jpg` still said
    top 0. They are also why a new photograph sometimes lands on a
    deleted one's coordinates and sometimes does not, which is what
    made the bug behind #198 inexplicable from the outside.

    THE SHIFT IS UNIFORM, so every distance she arranged survives it:
    this moves the composition, it does not rearrange it.
    """
    d = a_project(item)
    if not is_canvas(d):
        raise Refused("seule une page qui place ses photos a des positions.")
    here = photographs_in(d)
    plan, moved, forgotten = [], 0, 0
    for f in language_files(d):
        before = f.read_text(encoding="utf-8")
        table = frontmatter.map_of(frontmatter.header(before), "extra.shot")
        tops = []
        for name, raw in table.items():
            if name in here:
                got = re.search(r"top\s*=\s*(-?[\d.]+)", raw)
                tops.append(float(got.group(1)) if got else 0.0)
        lift = min(tops) if tops else 0.0
        after = before
        for name, raw in table.items():
            if name not in here:
                after = set_map_key(after, name, "", "extra.shot", rel(f))
                forgotten += 1
                continue
            if lift == 0:
                continue
            def one(key, fallback=0.0):
                got = re.search(key + r"\s*=\s*(-?[\d.]+)", raw)
                return float(got.group(1)) if got else fallback
            line = "{{ left = {}, top = {}, width = {} }}".format(
                _plain(one("left")), _plain(one("top") - lift),
                _plain(one("width", 100.0)))
            after = set_map_key(after, name, line, "extra.shot", rel(f))
            moved += 1
        plan.append((f, before, after))
    texts = []
    for f, before, after in plan:
        if after != before:
            texts.append({"path": rel(f), "before": before})
    if not texts:
        raise Refused("il n'y a rien à resserrer : ta composition commence"
                      " déjà en haut de la page.")
    for f, before, after in plan:
        if after != before:
            atomic(f, after)
    record("tidy_shots", texts, [])
    return {"lifted": lift, "moved": moved // max(1, len(plan)),
            "forgotten": forgotten // max(1, len(plan))}


def place_shot(item: str, name: str, left, top, width) -> dict:
    """Where one picture sits on the canvas, and how wide it is.

        [extra.shot]
        "vue sur la mer.jpg" = { left = 28, top = 4, width = 62 }

    ALL THREE ARE PERCENTAGES OF THE PAGE WIDTH, top included, so the
    composition scales with the window and keeps its proportions —
    which is what her reference does by being one tall image. See
    specs/the-canvas.md.

    CLAMPED, NOT REFUSED, exactly like `place`: she is dragging, and a
    drag that ends slightly off the edge should land on the edge
    rather than throw her work away with a sentence.

      left   0 .. 100, and left + width never passes 100, so nothing
             hangs off the right edge
      top    0 and up, with no ceiling: the canvas is as tall as its
             lowest picture, so dragging down makes the page longer
      width  5 .. 100. Below 5 it is a speck she cannot grab again,
             which is a trap rather than a composition

    Written to EVERY language file: a photograph is in one place, and
    a composition that differed between French and English would be
    two compositions to maintain.
    """
    d = a_project(item)
    if not is_canvas(d):
        raise Refused("seule une page qui place ses photos a des positions.")
    if name not in photographs_in(d):
        raise Refused("cette photo n'est pas là.")

    width = number(width, 5, 100, "la largeur")
    left = number(left, 0, 100 - width, "la position")
    # NO CEILING ON `top`. A canvas grows downwards as she drags, and
    # a clamp here would be a wall she cannot see. The only bound is
    # that a picture cannot sit above the page.
    top = number(top, 0, 100000, "la hauteur")

    line = "{{ left = {}, top = {}, width = {} }}".format(
        _plain(left), _plain(top), _plain(width))
    texts, wrote = [], 0
    planned = []
    for f in language_files(d):
        before = f.read_text(encoding="utf-8")
        planned.append((f, before,
                        set_map_key(before, name, line, "extra.shot", rel(f))))
    for f, before, after in planned:
        if after != before:
            texts.append({"path": rel(f), "before": before})
            atomic(f, after)
            wrote += 1
    if texts:
        record("place_shot", texts, [])
    return {"shot": name, "left": left, "top": top, "width": width,
            "files": wrote}


def _plain(n: float):
    """28.0 is written as 28 — TOML reads both, a person reads one."""
    return int(n) if float(n).is_integer() else n


def reorder(item: str, names: list) -> dict:
    """Where each photograph sits, written down. NOTHING IS RENAMED.

        [extra.place]
        "vue sur la mer.jpg" = 1
        "theodora.jpg" = 2

    THE POSITION IS A PROPERTY, NOT A NAME, and it had to become one
    twice over.

    Her names are hers. This used to rename the files into 01, 02, 03 …
    so that zola's alphabetical order was the order she had chosen, and
    that meant every arrangement overwrote whatever she had called her
    photographs — a thing the panel has no business doing, having just
    spent a slice establishing that the name decides nothing.

    AND IT DID NOT EVEN WORK. zola names a resized image from the SOURCE
    PATH and the resize parameters, and keeps the result in
    `static/processed_images`. Rename 03.jpg to 01.jpg and the thumbnail
    is still asked for under the name `01.<hash>.webp`, which is already
    sitting in the cache from the last build — so the page came back
    byte for byte identical and the photographs appeared to spring back
    to where they were. Verified by building before and after a reorder:
    the sources swap, the published thumbnails do not. Replacing a file
    under the same name DOES come through, which is why this was
    invisible until the names were already 01…NN and a second
    arrangement had nothing left to rename.

    So the files are left exactly alone and the templates walk the ranks
    — see the turn loop in `gallery.html` and `page.html`.

    A rank for a photograph that has since gone is harmless: nothing
    matches it. They are left behind rather than swept, like `[extra.alt]`
    before them.
    """
    d = a_project(item)
    # `photographs_in`, WHICH IS THE LIST THE PANEL SENDS. This had its
    # own listing that kept `page-NN` — a dossier's pages, drawn from
    # the PDF — so on any project holding a PDF the panel's order was
    # short by however many pages the document had and every
    # arrangement came back "ce ne sont pas les mêmes photos". Nothing
    # in the tree has dossier pages yet, which is the only reason this
    # was never seen.
    # A CANVAS HAS NO ORDER TO GIVE. travail sélectionné places each
    # picture by a left, a top and a width — `selection.html` reads no
    # rank at all — so writing one there was a gesture that saved
    # something nothing would ever read, and the panel's list then
    # showed an order the page did not have. The mirror of place_shot
    # refusing a gallery. Found by audit 2.
    if is_canvas(d):
        raise Refused("ici chaque photo a sa place sur la page :"
                      " déplace-la sur la page plutôt que dans la liste.")
    have = photographs_in(d)
    if sorted(names) != sorted(have):
        raise Refused("ce ne sont pas les mêmes photos.")
    texts, wrote = [], 0
    # every file planned before any is written — see place()
    planned = []
    for f in language_files(d):
        before = f.read_text(encoding="utf-8")
        after = before
        for i, n in enumerate(names, start=1):
            after = set_map_key(after, n, str(i), "extra.place", rel(f))
        planned.append((f, before, after))
    for f, before, after in planned:
        if after != before:
            texts.append({"path": rel(f), "before": before})
            atomic(f, after)
            wrote += 1
    if texts:
        record("reorder", texts, [])
    return {"order": list(names), "files": wrote}


def remove_image(item: str, name: str) -> dict:
    """One of HER PHOTOGRAPHS to the bin, and nothing else.

    It took any name and resolved it as a path, so
    `name = "../../_index.md"` binned the home desk's content file —
    `inside()` kept it under content/ and nothing asked whether it was
    a photograph of this project at all. The panel only ever sends a
    name from the list it drew, which is why it was never seen; a
    closed list of verbs has to close anyway. See specs/the-audit.md.
    """
    d = a_project(item)
    if name not in photographs_in(d):
        raise Refused("cette photo n'est pas là.")
    f = d / name
    if not f.is_file():
        raise Refused("cette photo n'existe pas.")
    TRASH.mkdir(parents=True, exist_ok=True)
    bin_ = TRASH / str(int(time.time() * 1000))
    bin_.mkdir()
    dest = bin_ / f.name
    shutil.move(str(f), str(dest))
    record("remove_image", [], [{"from": rel(f), "to": rel(dest)}])
    # AND `zola serve` HAS TO BE TOLD. It watches modification times, and
    # a photograph that LEAVES the folder changes nobody's: the content
    # file is untouched, so the preview went on serving a picture that is
    # in the bin. She threw one away, the panel said jetée, and the page
    # still showed it until she quit and ran preview.command again —
    # which reads as the panel not having done anything.
    #
    # Proven on Bernardo's own running preview: his page served thirteen
    # photographs while a fresh build served twelve, and this line took
    # it to twelve without a restart. See nudge(), which exists for the
    # same blind spot in `move`.
    #
    # ponytail: the other verbs that bin a file all write something in
    # its place — a new icon, a new affiche, a front-matter key — and
    # that write is itself the nudge. This is the one gesture that takes
    # a file away and leaves nothing behind. A verb that ever bins
    # WITHOUT replacing needs this line too.
    nudge(d)
    return {"binned": f.name}
