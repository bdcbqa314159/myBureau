#!/usr/bin/env python3
"""Does the site survive the mistakes a person actually makes?

    python3 tools/content-check.py          # run every case
    python3 tools/content-check.py --keep   # leave the scratch build to inspect

The content contract is "drop a folder in and it works". That promise is
only worth something if it holds when the folder is wrong — and the
templates have been rewritten several times since anyone last checked.

Each case copies the whole site into a scratch directory, adds one
realistic mistake, builds, and reads the HTML. Nothing here touches the
real content/ — a case that corrupts something corrupts a copy.

A case is not "does it build". A build can succeed and still have lost
the icon, stacked two folders on the same pixel, or given two pages the
same view-transition-name so the morph silently dies. So each case says
what it expects to SEE.
"""
from __future__ import annotations

import argparse
import contextlib
import json
import pathlib
import re
import shutil
import socket
import struct
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request

ROOT = pathlib.Path(__file__).resolve().parent.parent

sys.path.insert(0, str(ROOT / "tools"))
import filetypes  # noqa: E402
import gif  # noqa: E402
# `src` is here so a case that asks about the TypeScript reads the
# scratch copy like every other source check, rather than reaching back
# into the repository it is supposed to be testing a copy of. Added by
# audit 6, for the breakpoint the script and the stylesheet both hold.
COPY = ["content", "templates", "static", "tools", "config.toml", "sass", "src"]

FRONT = '+++\ntitle = "{title}"\n{extra}+++\n\nUn texte.\n'

# The smallest thing a browser will accept as a PDF. The build only copies
# it, but a file that is not a PDF would make the cases that use it prove
# nothing about the one thing they are for.
# The smallest thing that is recognisably a GIF, written here rather
# than drawn, so the bytes are ours and identical on every machine. It
# carries the NETSCAPE2.0 block, which is what makes a GIF loop — the
# point of the whole convention.
TINY_GIF = (b"GIF89a" + bytes([2, 0, 2, 0, 0x80, 0, 0])
            + b"\xff\xff\xff\x00\x00\x00"
            + b"\x21\xff\x0bNETSCAPE2.0\x03\x01\x00\x00\x00"
            + b"\x3b")

# A DRAWING OF HERS, which has to be a raster file and must not be one
# of our SVGs — that is the whole distinction the `is-drawn` face makes.
# Written here rather than drawn for the same reason as TINY_GIF: the
# bytes are ours and identical on every machine. 8x6 with an alpha
# channel, because transparent corners are what made a photograph's
# box shadow wrong on a drawing.
def _tiny_png(w: int = 8, h: int = 6) -> bytes:
    import zlib
    def chunk(kind: bytes, payload: bytes) -> bytes:
        return (struct.pack(">I", len(payload)) + kind + payload
                + struct.pack(">I", zlib.crc32(kind + payload) & 0xFFFFFFFF))
    ihdr = struct.pack(">IIBBBBB", w, h, 8, 6, 0, 0, 0)   # 8-bit RGBA
    # one filter byte, then RGBA per pixel. The first column is
    # transparent, so the file genuinely has corners to see through.
    row = b"\x00" + b"".join(bytes([200, 170, 60, 0 if x == 0 else 255])
                             for x in range(w))
    rows = row * h
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr)
            + chunk(b"IDAT", zlib.compress(rows)) + chunk(b"IEND", b""))


TINY_PNG = _tiny_png()

TINY_PDF = (b"%PDF-1.4\n"
            b"1 0 obj<</Type/Catalog/Pages 2 0 R>>endobj\n"
            b"2 0 obj<</Type/Pages/Kids[3 0 R]/Count 1>>endobj\n"
            b"3 0 obj<</Type/Page/Parent 2 0 R/MediaBox[0 0 595 842]>>endobj\n"
            b"trailer<</Root 1 0 R>>\n%%EOF\n")


def site(tmp: pathlib.Path) -> pathlib.Path:
    """A disposable copy of the site, minus the heavy placeholder photos
    we do not need to rebuild for every case."""
    d = tmp / "site"
    d.mkdir()
    for name in COPY:
        src = ROOT / name
        if not src.exists():
            continue
        if src.is_dir():
            shutil.copytree(src, d / name, symlinks=True)
        else:
            shutil.copyfile(src, d / name)
    # A BUREAU OF OURS, ALWAYS. Every case that needed somewhere to put
    # a project put it in `content/da` — twenty-six places — so when she
    # renames her bureaus or makes her own, which is the whole point of
    # the thing, 29 of 66 cases held. The host is ours now and the cases
    # do not have to ask for it.
    a_bureau(d)
    # AND A SECOND ONE, because one case is about the same project name
    # in two different bureaus — it used `da` and `graphic-design`.
    a_bureau(d, "un-autre-bureau", at=(58, 62))
    return d


def build(d: pathlib.Path) -> tuple[bool, str]:
    r = subprocess.run(["zola", "build"], cwd=d, capture_output=True, text=True)
    return r.returncode == 0, (r.stderr or "") + (r.stdout or "")


@contextlib.contextmanager
def serving(d: pathlib.Path):
    """A real `zola serve` over the scratch copy, and a way to read it.

    THE ONE THING A BUILD CANNOT SHOW. Every other case here asks zola
    to BUILD, and a build always reads the tree exactly as it is now.
    What she uses is `zola serve`, which rebuilds from a file watcher —
    and a watcher can miss a change that a build could never miss.

    That is not hypothetical: it is the bug this helper was written for.
    `remove_image` moved a photograph to the bin, which changes no
    content file's modification time, so the preview went on serving a
    picture that was no longer there. Every suite was green. Bernardo's
    own preview served thirteen photographs while a fresh build served
    twelve, and nothing in this repository could tell the difference.

    Yields `get(path)`, which fetches a page as a string.
    """
    with socket.socket() as s:                 # a port nobody is on
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    proc = subprocess.Popen(
        ["zola", "serve", "--interface", "127.0.0.1", "--port", str(port)],
        cwd=d, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    def get(rel: str) -> str:
        url = "http://127.0.0.1:{}/{}".format(port, rel.lstrip("/"))
        try:
            with urllib.request.urlopen(url, timeout=5) as r:
                return r.read().decode("utf-8", "replace")
        except (urllib.error.URLError, OSError):
            return ""

    try:
        # IT IS NOT UP THE MOMENT IT IS SPAWNED. Poll rather than sleep a
        # guessed number of seconds: a fixed sleep is either slower than
        # it needs to be or flaky, and usually both on a loaded machine.
        for _ in range(120):
            if get("index.html") or get(""):
                break
            time.sleep(0.25)
        yield get
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=10)
        except subprocess.TimeoutExpired:
            proc.kill()


def until(get, rel: str, holds, seconds: float = 20.0) -> str:
    """Fetch until the page satisfies `holds`, or give up and hand back
    whatever it last said.

    A rebuild is not instant, so an assertion made immediately after a
    write is an assertion about the watcher's reflexes. Polling asserts
    what the page SETTLES on, which is the only thing she can see.
    """
    last = ""
    end = time.time() + seconds
    while time.time() < end:
        last = get(rel)
        if holds(last):
            return last
        time.sleep(0.25)
    return last


def verbs_on(d: pathlib.Path):
    """The panel's verbs, pointed at the SCRATCH tree.

    Every path it writes through has to be repointed, trash and journal
    included — miss one and a case that looks like it is editing a copy
    is editing the repository.
    """
    import importlib.util
    spec = importlib.util.spec_from_file_location(
        "verbs_under_test", d / "tools" / "studio" / "verbs.py")
    mod = importlib.util.module_from_spec(spec)
    sys.path.insert(0, str(d / "tools"))
    try:
        spec.loader.exec_module(mod)
    finally:
        sys.path.pop(0)
    mod.ROOT, mod.CONTENT = d, d / "content"
    mod.CONFIG = d / "config.toml"
    mod.STUDIO = d / ".studio"
    mod.JOURNAL = mod.STUDIO / "journal.jsonl"
    mod.TRASH = mod.STUDIO / "trash"
    mod.TRASH.mkdir(parents=True, exist_ok=True)
    return mod


def page(d: pathlib.Path, rel: str) -> str:
    p = d / "public" / rel
    return p.read_text(encoding="utf-8") if p.exists() else ""


# ---------------------------------------------------------------------
# the cases. each returns a list of (what was expected, did it hold)
# ---------------------------------------------------------------------

def case_no_icon(d: pathlib.Path) -> list[tuple[str, bool]]:
    """A project with no icon file and no declared icon."""
    p = d / "content" / "un-bureau" / "sans-icone"
    p.mkdir()
    (p / "index.md").write_text(FRONT.format(title="sans icone.png", extra=""))
    ok, log = build(d)
    h = page(d, "un-bureau/index.html")
    return [
        ("builds", ok),
        ("the project appears on the bureau", "sans icone.png" in h),
        ("a generic icon stands in", bool(re.search(r'sans-icone.*?<img[^>]+src="[^"]*icons/', h, re.S))
                                      or "icons/photo.svg" in h),
    ]


def case_shouting_extension(d: pathlib.Path) -> list[tuple[str, bool]]:
    """PHOTO.JPG straight off a camera — capitals everywhere.

    Two paths have to be case-blind, not one: the FILE extension, which
    now decides whether a picture becomes the project's icon, and the
    TITLE extension, which still decides the drawn icon when a folder has
    no picture at all.
    """
    p = d / "content" / "un-bureau" / "criard"
    p.mkdir()
    (p / "index.md").write_text(FRONT.format(title="CRIARD.JPG", extra=""))
    shutil.copyfile(ROOT / "kit/photos/01-landscape-1800x1200.jpg", p / "GRANDE.JPG")
    q = d / "content" / "un-bureau" / "criard-vide"
    q.mkdir()
    (q / "index.md").write_text(FRONT.format(title="VIDE.JPG", extra=""))
    ok, log = build(d)
    h = page(d, "un-bureau/criard/index.html")
    desk = page(d, "un-bureau/index.html")

    def img_of(slug: str) -> str:
        m = re.search(r'<a class="icon[^"]*"[^>]*data-vt="' + re.escape(slug)
                      + r'"[^>]*>\s*(<img[^>]*>)', desk, re.S)
        return m.group(1) if m else ""

    return [
        ("builds", ok),
        ("the capitalised image is resized like any other", "processed_images" in h),
        ("GRANDE.JPG is recognised as a picture and becomes the icon",
         "is-photo" in img_of("un-bureau-criard")),
        ("with no picture at all, VIDE.JPG still picks the drawn photo icon",
         "icons/photo.svg" in img_of("un-bureau-criard-vide")),
    ]


def case_same_name_twice(d: pathlib.Path) -> list[tuple[str, bool]]:
    """The same project name in two different bureaus."""
    for parent in ("un-bureau", "un-autre-bureau"):
        p = d / "content" / parent / "jumeau"
        p.mkdir()
        (p / "index.md").write_text(FRONT.format(title="jumeau.pdf", extra=""))
    ok, log = build(d)
    a = re.findall(r"view-transition-name:([\w-]+)", page(d, "un-bureau/jumeau/index.html"))
    b = re.findall(r"view-transition-name:([\w-]+)", page(d, "un-autre-bureau/jumeau/index.html"))
    return [
        ("builds", ok),
        ("both pages exist", bool(a) and bool(b)),
        ("their transition names differ, so the morph is not ambiguous", a != b),
    ]


def case_new_bureau(d: pathlib.Path) -> list[tuple[str, bool]]:
    """A new top-level bureau, which nobody remembered to add to the nav."""
    p = d / "content" / "scenographie"
    p.mkdir()
    (p / "_index.md").write_text(FRONT.format(
        title="scenographie", extra='template = "section.html"\n'))
    ok, log = build(d)
    h = page(d, "index.html")
    nav = re.search(r'<nav class="bar-nav">.*?</nav>', h, re.S)
    return [
        ("builds", ok),
        ("it appears on the desktop", "scenographie" in h),
        ("it appears in the bandeau without anyone editing a list",
         bool(nav) and "scenographie" in nav.group(0)),
    ]


def case_no_position(d: pathlib.Path) -> list[tuple[str, bool]]:
    """Three folders with no x/y — the stacking case."""
    for n in ("un", "deux", "trois"):
        p = d / "content" / f"libre-{n}"
        p.mkdir()
        (p / "_index.md").write_text(FRONT.format(
            title=f"libre {n}", extra='template = "section.html"\n'))
    ok, log = build(d)
    h = page(d, "index.html")
    # an unplaced icon is given a slot, which _icon.html turns into a
    # percentage pair — so "did it stack" is "are any two identical"
    spots = re.findall(r"--x:\s*([\d.]+)%?;\s*--y:\s*([\d.]+)", h)
    mine = [s for s in spots if s not in
            [(str(x), str(y)) for x, y in ((66, 66), (14, 52), (78, 22),
                                           (28, 26), (52, 30), (52, 58), (30, 72))]]
    return [
        ("builds", ok),
        ("three new icons were placed", len(mine) >= 3),
        ("no two icons landed on the same spot", len(spots) == len(set(spots))),
    ]


def case_awkward_name(d: pathlib.Path) -> list[tuple[str, bool]]:
    """Spaces, an apostrophe and an accent in a folder name."""
    p = d / "content" / "un-bureau" / "l'ete prochain"
    p.mkdir()
    (p / "index.md").write_text(FRONT.format(title="l'été prochain.jpg", extra=""))
    ok, log = build(d)
    h = page(d, "un-bureau/index.html")
    href = re.search(r'href="([^"]*ete-prochain[^"]*)"', h)
    landed = href and (d / "public" / href.group(1).split("/myBureau/")[-1] / "index.html").exists()
    return [
        ("builds", ok),
        ("the link is slugified, not left with spaces", bool(href)),
        ("and it points at a page that exists", bool(landed)),
    ]


def case_empty_project(d: pathlib.Path) -> list[tuple[str, bool]]:
    """A project page with no images at all — the half-finished one."""
    p = d / "content" / "un-bureau" / "a-venir"
    p.mkdir()
    (p / "index.md").write_text(FRONT.format(title="a venir.txt", extra=""))
    ok, log = build(d)
    h = page(d, "un-bureau/a-venir/index.html")
    return [
        ("builds", ok),
        ("the page still renders its text", "Un texte." in h),
        ("and still offers a way back", "←" in h),
    ]


def case_untranslated_page(d: pathlib.Path) -> list[tuple[str, bool]]:
    """A page added in French only, after the English site exists."""
    p = d / "content" / "un-bureau" / "nouveau"
    p.mkdir()
    (p / "index.md").write_text(FRONT.format(title="nouveau.jpg", extra=""))
    ok, log = build(d)
    return [
        ("builds", ok),
        ("it is on the French bureau", "nouveau.jpg" in page(d, "un-bureau/index.html")),
        ("the English bureau is not broken by its absence",
         "<nav" in page(d, "en/un-bureau/index.html")),
        ("tools/i18n.py names it as missing",
         "un-bureau/nouveau" in subprocess.run([sys.executable, str(d / "tools/i18n.py")],
                                        cwd=d, capture_output=True, text=True).stdout),
    ]


def case_the_panel_sees_what_the_site_renders(d: pathlib.Path) -> list[tuple[str, bool]]:
    """The dashboard must not become a third opinion about the content.

    The templates decide what a desk holds and where. look.py has its own
    reading. tools/studio/model.py now has a third, and three readings of
    one set of rules drift — quietly, because each is self-consistent.

    So: whatever the panel says is on a desk, and where, is checked
    against the HTML the site actually rendered.
    """
    # An EMPTY folder inside a bureau: the one case where the rule bites.
    # It would open as a window if it had anything in it, and opens a
    # page because it does not. Without this in the tree the clause never
    # fires and the guard below cannot tell whether the panel knows.
    vide = d / "content" / "un-bureau" / "vide"
    vide.mkdir()
    (vide / "_index.md").write_text(FRONT.format(
        title="vide", extra='template = "section.html"\n'))
    (vide / "_index.en.md").write_text(FRONT.format(
        title="empty", extra='template = "section.html"\n'))

    ok, log = build(d)
    r = subprocess.run([sys.executable, "tools/studio/model.py"], cwd=d,
                       capture_output=True, text=True)
    if r.returncode != 0:
        return [("builds", ok), ("the model runs at all", False)]
    tree = json.loads(r.stdout)

    where = {"desk": None}
    wrong_count, wrong_spot, missing = [], [], []
    for desk in tree["desks"]:
        rel = desk["path"][len("content"):].strip("/")
        html = page(d, (rel + "/index.html") if rel else "index.html")
        if not html or desk["gallery"]:
            continue
        main = re.search(r'<main class="desk".*?</main>', html, re.S)
        if main is None:
            continue
        rendered = {}
        for m in re.finditer(r'<a class="icon[^"]*"([^>]*)>', main.group(0)):
            vt = re.search(r'data-vt="([^"]+)"', m.group(1))
            # a declared position is an integer; the loose grid used to
            # write a float. Accept either, or this silently matches
            # nothing and passes by seeing no icons at all.
            xy = re.search(r'--x:([\d.]+)%; --y:([\d.]+)%', m.group(1))
            if vt and xy:
                rendered[vt.group(1)] = (xy.group(1), xy.group(2))
        # every thing the panel would draw has to be on the real desk
        for it in desk["on"]:
            # about me.txt is a window declared in [extra.items], so it
            # has no path of its own and carries the home desk's. Zola
            # slugifies the NAME she typed there. If that name is ever
            # changed and the panel is not, this is where it shows up: the
            # row would point at an icon the desk does not render.
            slug = ("about-me-txt" if it["kind"] == "about"
                    else it["path"][len("content/"):].replace("/", "-"))
            if slug not in rendered:
                missing.append(slug)
            elif it["x"] is not None and (
                    float(rendered[slug][0]) != float(it["x"])
                    or float(rendered[slug][1]) != float(it["y"])):
                wrong_spot.append((slug, it["x"], it["y"], rendered[slug]))
        # and the panel must not be missing one the desk shows
        shown = {s for s in rendered if "-" in s or True}
        if len(desk["on"]) and len(shown) < len(desk["on"]):
            wrong_count.append(desk["path"])

    # NO FOLDER OPENS A WINDOW. A second-class folder used to open a
    # little window listing its contents; it goes to its own page now,
    # which is what the brief asked for. Two ways that could come back —
    # a data-window left on a folder icon, or a folder navigating to a
    # page nobody built — and the second is silent in a browser.
    windowed, pageless = [], []
    by_path = {k["path"]: k for k in tree["desks"]}
    for desk in tree["desks"]:
        rel = desk["path"][len("content"):].strip("/")
        html = page(d, (rel + "/index.html") if rel else "index.html")
        if not html:
            continue
        for child in desk["on"]:
            # about me.txt is a window and carries the home desk's own
            # path, so by_path would find it and call it a folder.
            if child["kind"] != "folder":
                continue
            here = child["path"][len("content/"):]
            if 'data-window="folder-{}"'.format(here.replace("/", "-")) in html:
                windowed.append(child["path"])
            if not page(d, here + "/index.html"):
                pageless.append(child["path"])

    return [
        ("builds", ok),
        ("the panel reads every desk the site has",
         len(tree["desks"]) == len(list((d / "content").rglob("_index.md")))),
        ("no folder on any desk opens a window", windowed == []),
        ("and every folder navigates to a page that was really built",
         pageless == []),
        ("everything it would draw is really on that desk", missing == []),
        ("about me.txt is one of the things it draws, and the desk has it",
         any(c["kind"] == "about" for c in by_path["content"]["on"])
         and "about-me-txt" not in missing),
        ("and at the position the site actually rendered", wrong_spot == []),
        ("it is not missing icons the desk shows", wrong_count == []),
    ]


def case_wallpaper_lives_in_the_folder(d: pathlib.Path) -> list[tuple[str, bool]]:
    """A desk's background is a file in the desk's own folder.

    It used to be a path typed into the front matter — of BOTH language
    files, pointing at something in static/. Changing one and not the
    other left a language on the old picture with nothing to say so, and
    it was the only thing in this engine that did not live where the
    content lives.
    """
    photo = (ROOT / "kit" / "photos" / "01-landscape-1800x1200.jpg").read_bytes()
    other = (ROOT / "kit" / "wallpapers" / "wallpaper-calm-2000x1125.jpg").read_bytes()
    # NOTHING ABOVE, BY CONSTRUCTION. One expectation below is about the
    # drawn fallback a bureau gets when no wallpaper is declared
    # anywhere above it — and the home desk is above everything. So the
    # home wallpaper comes out of the scratch copy here.
    #
    # It used to depend on this repository's home desk simply not having
    # one. The client dropped a wallpaper on hers, which is what the box
    # is for, every bureau in her sandbox inherited it, and her deploy
    # went red on a fallback she had never seen.
    for stray in sorted((d / "content").glob("wallpaper.*")):
        stray.unlink()
    # a brand new bureau, with nothing but a wallpaper dropped in
    p = d / "content" / "scenographie"
    p.mkdir()
    (p / "_index.md").write_text(FRONT.format(
        title="scenographie", extra='template = "section.html"\n'))
    (p / "_index.en.md").write_text(FRONT.format(
        title="scenography", extra='template = "section.html"\n'))
    (p / "wallpaper.jpg").write_bytes(photo)
    q = p / "dedans"
    q.mkdir()
    (q / "_index.md").write_text(FRONT.format(
        title="dedans", extra='template = "section.html"\n'))
    # A FOLDER THAT OPENS A PAGE, with a wallpaper still beside it —
    # which is the state every converted desk is in. Without a rule the
    # wallpaper is rendered as her first photograph, full width, at the
    # top of the page. The real content cannot test this: its dead
    # wallpapers were deleted, so the check would pass by having
    # nothing to find.
    w = d / "content" / "affiche"
    w.mkdir()
    (w / "_index.md").write_text(FRONT.format(
        title="affiche", extra='template = "page.html"\n'), encoding="utf-8")
    (w / "wallpaper.jpg").write_bytes(other)
    (w / "01.jpg").write_bytes(photo)
    # A folder inside it holding NOTHING BUT a wallpaper, which is the
    # only arrangement where the listing rule bites: `01.jpg` sorts
    # before `wallpaper.jpg`, so wherever a real photograph exists it
    # wins on order alone and the rule is never consulted. A converted
    # desk with no photographs of its own is exactly this folder.
    wd = w / "dedans"
    wd.mkdir()
    (wd / "_index.md").write_text(FRONT.format(
        title="dedans", extra='template = "page.html"\n'), encoding="utf-8")
    (wd / "wallpaper.jpg").write_bytes(other)

    # and one with nothing at all, anywhere above it
    n = d / "content" / "nue"
    n.mkdir()
    (n / "_index.md").write_text(FRONT.format(
        title="nue", extra='template = "section.html"\n'))
    ok, log = build(d)

    def wall(rel: str) -> str:
        m = re.search(r"--wallpaper:url\('([^']*)", page(d, rel))
        return m.group(1).split("/")[-1] if m else "none"

    fr, en = wall("scenographie/index.html"), wall("en/scenographie/index.html")
    return [
        ("builds", ok),
        ("dropping the file in is the whole of it", fr.startswith("wallpaper.")),
        ("and it serves BOTH languages, with nothing edited twice", fr == en),
        ("a bureau inside it inherits, rather than needing its own copy",
         wall("scenographie/dedans/index.html") == fr),
        # THE FALLBACK, and the case has to CONSTRUCT the condition for
        # it rather than hope the real tree still satisfies it.
        #
        # `nue` is a bureau with no wallpaper of its own, and the
        # fallback only shows when nothing ABOVE it declares one either
        # — so this quietly depended on the home desk having no
        # wallpaper. The client dropped one on hers, every bureau in the
        # sandbox inherited it, and her deploy went red on an
        # expectation about a drawn fallback she had never seen. The
        # home wallpaper is removed from the scratch copy above for
        # exactly this line.
        ("a bureau with no wallpaper anywhere above it still is not black",
         wall("nue/index.html").startswith("wall-home"),
         wall("nue/index.html")),
        # THE THREE BEHAVIOURS, named here because they drifted once:
        # the brief puts DA and graphic design together — "Page DA :
        # même concept que la page graphic design" — and both are
        # desks. travail sélectionné is the page with the route on it,
        # and pellicules is the gallery. Each is a different thing and
        # none of them is the default.
        ("DA is a desk and keeps its own wallpaper",
         wall("un-bureau/index.html").startswith("wallpaper.")),
        ("graphic design is a desk too, as the brief pairs it with DA",
         wall("un-autre-bureau/index.html").startswith("wallpaper.")
         and '<main class="desk"' in page(d, "un-autre-bureau/index.html")),
        # IT IS A CANVAS NOW, not a road — it holds photographs itself
        # and she puts each one where she wants it. What this case is
        # about is unchanged: a wallpaper belongs to a desk, and this
        # is not one. See specs/the-canvas.md.
        ("travail sélectionné is the PAGE, so it has no wallpaper",
         wall("travail-selectionne/index.html") == "none"
         and 'class="canvas"' in page(d, "travail-selectionne/index.html")),
        ("and the canvas belongs to it alone, not to a desk",
         'class="canvas"' not in page(d, "un-autre-bureau/index.html")),
        ("and neither does a folder on a desk — it is a page too",
         wall("da/maison-cosette/index.html") == "none"),
        ("a wallpaper left beside a page is not rendered as one of her"
         " photographs, which is what it would be without the rule",
         page(d, "affiche/index.html").count("<figure") == 1),
        # THE ROUTE IS GONE and this expectation with it. A folder
        # holding nothing but a wallpaper contributed nothing to a
        # road; there is no road, because travail sélectionné was the
        # only page that had one and it is a canvas now. The same
        # exposure — a wallpaper sitting beside her photographs and
        # being drawn as one — is asserted on the canvas itself, in
        # `travail sélectionné is a canvas`. Not deleted silently:
        # see specs/the-canvas.md.
        ("a folder-page lays nothing out for its children any more",
         'class="proj-route"' not in page(d, "affiche/index.html")),
        ("no front matter in the whole site still types a wallpaper path",
         not any("wallpaper =" in f.read_text(encoding="utf-8")
                 for f in (d / "content").rglob("_index*.md"))),
    ]


def case_declared_wallpaper(d: pathlib.Path) -> list[tuple[str, bool]]:
    """A bureau that declares a wallpaper the old way, by path.

    Dropping `wallpaper.jpg` into the folder is how this is done now, but
    the declared form still works and has to keep working — somebody will
    have it in a branch. This also caught a real one once: the pellicules
    gallery declared a wallpaper for months and it was never rendered,
    because body.gallery is a deliberate dark room. A line in a content
    file that quietly does nothing is what this contract exists to
    prevent."""
    p = d / "content" / "tapisserie"
    p.mkdir()
    (p / "_index.md").write_text(FRONT.format(
        title="tapisserie",
        extra='template = "section.html"\n\n[extra]\nwallpaper = "img/wall-home.jpg"\n'))
    ok, log = build(d)
    h = page(d, "tapisserie/index.html")
    used = re.search(r"--wallpaper:url\('([^']+)'\)", h)
    return [
        ("builds", ok),
        ("the declared wallpaper is actually rendered", bool(used)),
        ("it went through the resize pipeline rather than being served raw",
         bool(used) and "processed_images" in used.group(1)),
        ("a phone gets a smaller one", "--wallpaper-narrow" in h),
    ]


def case_alt_text(d: pathlib.Path) -> list[tuple[str, bool]]:
    """Alt text written in front matter reaches the image."""
    p = d / "content" / "un-bureau" / "decrit"
    p.mkdir()
    (p / "index.md").write_text(
        '+++\ntitle = "decrit.jpg"\n\n[extra.alt]\n"01.jpg" = "Une plage au crepuscule."\n+++\n\nUn texte.\n')
    shutil.copyfile(ROOT / "kit/photos/01-landscape-1800x1200.jpg", p / "01.jpg")
    shutil.copyfile(ROOT / "kit/photos/07-busy-1600x1000.jpg", p / "02.jpg")
    ok, log = build(d)
    h = page(d, "un-bureau/decrit/index.html")
    return [
        ("builds", ok),
        ("the described photograph carries its description",
         'alt="Une plage au crepuscule."' in h),
        ("the one with no description stays alt=\"\" rather than inventing one",
         h.count('alt=""') >= 1),
    ]


def a_project(d: pathlib.Path, into: str = "un-bureau",
              name: str = "un-projet",
              title: "str | None" = None, photographs: int = 1,
              kind: str = "page", extra: str = "") -> pathlib.Path:
    """A project of OURS, with photographs of ours, in both languages.

    Twelve cases borrowed one of hers — `da/theodora-01`,
    `da/maison-cosette`, `da/junes-cry`, `graphic-design/calendar` — as
    the thing to read an h1 off, to drop a `._` file into, or to give a
    face to. They passed while those folders existed.
    """
    q = d / "content" / into / name
    q.mkdir(parents=True, exist_ok=True)
    block = '[extra]\nkind = "{}"\n{}'.format(kind, extra) if kind else extra
    for lang in ("", ".en"):
        (q / "index{}.md".format(lang)).write_text(
            FRONT.format(title=title or name, extra=block), encoding="utf-8")
    pool = sorted((ROOT / "kit" / "photos").glob("*.jpg"))
    for i in range(1, photographs + 1):
        (q / "{:02d}.jpg".format(i)).write_bytes(
            pool[(i - 1) % len(pool)].read_bytes())
    return q


def a_film(d: pathlib.Path, into: str = "un-bureau", name: str = "un-film",
           poster: bool = True) -> pathlib.Path:
    """A film of ours: the clip, and the affiche that is its face."""
    q = a_project(d, into, name, photographs=0, kind="video")
    (q / "film.mp4").write_bytes((ROOT / "kit/films/clip-3s.mp4").read_bytes())
    if poster:
        (q / "poster.jpg").write_bytes(
            (ROOT / "kit/photos/07-busy-1600x1000.jpg").read_bytes())
    return q


def a_bureau(d: pathlib.Path, name: str = "un-bureau",
             extra: str = "", wallpaper: bool = True,
             at: tuple = (80, 80)) -> pathlib.Path:
    """A BUREAU of ours on the main desktop, so a case that needs a desk
    does not need one of hers.

    Out of the bandeau: a fixture is not a place on her site.
    """
    q = d / "content" / name
    q.mkdir(parents=True, exist_ok=True)
    for lang in ("", ".en"):
        (q / "_index{}.md".format(lang)).write_text(
            '+++\ntitle = "{t}"\ntemplate = "section.html"\n\n'
            '[extra]\nkind = "folder"\nband = false\nx = {x1}\ny = {y1}\n{x}+++\n'
            .format(t=name.replace("-", " "), x=extra,
                    x1=at[0], y1=at[1]), encoding="utf-8")
    if wallpaper:
        (q / "wallpaper.jpg").write_bytes(
            (ROOT / "kit/wallpapers/wallpaper-calm-2000x1125.jpg").read_bytes())
    return q


def a_folder(d: pathlib.Path, into: str = "un-bureau",
             name: str = "un-dossier",
             children: int = 2, extra: str = "") -> pathlib.Path:
    """A folder of ours with things inside it — a second-class folder,
    which renders as a page and wears a folder's face on the desk."""
    q = d / "content" / into / name
    q.mkdir(parents=True, exist_ok=True)
    for lang in ("", ".en"):
        (q / "_index{}.md".format(lang)).write_text(
            '+++\ntitle = "{t}"\n\n[extra]\nkind = "folder"\n{x}+++\n'.format(
                t=name.replace("-", " "), x=extra), encoding="utf-8")
    for i in range(1, children + 1):
        a_project(d, "{}/{}".format(into, name), "dedans-{}".format(i))
    return q


def still_the_demonstration() -> bool:
    """Is the content in this repository still the demonstration?

    TWO CASES ASSERT THE DEMO ITSELF — that the bandeau carries the four
    words from her brief, and that GUIDE.fr.md names every folder on the
    main desktop. Both are right while this repository is the engine's
    demonstration, and both go false the day somebody forks it and puts
    their own work in: *DA* becomes *mes travaux*, and the guide — which
    is written for her, in French, and which she cannot be expected to
    edit — stops matching.

    A red check there is not a finding, it is the suite shouting at the
    owner of a fork about a file that is not theirs. And on her fork a
    red check means NO DEPLOY, so it would cost her the published site.

    So: the two of them hold while the demonstration is here and say
    out loud that they stepped aside once it is gone.
    """
    here = ROOT / "content"
    return all((here / name).is_dir()
               for name in ("da", "graphic-design", "pellicules"))


def a_gallery(d: pathlib.Path, how_many: int = 12,
              name: str = "une-galerie", extra: str = "") -> pathlib.Path:
    """A gallery of OUR photographs, so no case depends on hers.

    Five cases read `content/pellicules` and asserted how many pictures
    came back — twelve, or at least eight. Those are facts about her
    content, and she empties and refills that folder from the panel;
    that is what the panel is FOR. The week this was written, an hour
    of Bernardo using it read as five regressions.

    THE RULE, which #191 settled and this finishes: a case may read a
    file of hers for its BYTES — a photograph has to come from
    somewhere — but never for how many there are, what they are called,
    or where she put them.

    Out of the bandeau, because a fixture is not a place on her site.
    """
    g = d / "content" / name
    g.mkdir()
    front = ('+++\ntitle = "{t}"\ntemplate = "gallery.html"\n\n'
             '[extra]\nkind = "folder"\nband = false\n{x}+++\n')
    for lang in ("", ".en"):
        (g / "_index{}.md".format(lang)).write_text(
            front.format(t=name.replace("-", " "), x=extra), encoding="utf-8")
    # OURS, from the kit, and DIFFERENT from one another: a gallery of
    # twelve copies of one file would let a check about order or about
    # which picture is which pass while reading the wrong one.
    pool = sorted((ROOT / "kit" / "photos").glob("*.jpg"))
    for i in range(1, how_many + 1):
        (g / "{:02d}.jpg".format(i)).write_bytes(
            pool[(i - 1) % len(pool)].read_bytes())
    return g


def _gif_shape(p: pathlib.Path) -> tuple:
    """(width, height) from a GIF's screen descriptor — bytes 6..10.

    Little-endian, unlike every other header here, which is a fact
    about GIF rather than a mistake.
    """
    d = p.read_bytes()[:10]
    if d[:3] != b"GIF":
        return (0, 0)
    return (int.from_bytes(d[6:8], "little"),
            int.from_bytes(d[8:10], "little"))


def jpeg_width(p: pathlib.Path) -> int:
    """How wide a JPEG is, so a fixture can pick by size not by name."""
    d = p.read_bytes()
    i = 2
    while i < len(d) - 9:
        if d[i] != 0xFF:
            i += 1
            continue
        m = d[i + 1]
        if m in (0xC0, 0xC1, 0xC2, 0xC3):
            return struct.unpack(">H", d[i + 7:i + 9])[0]
        if m in (0xD8, 0xD9) or 0xD0 <= m <= 0xD7:
            i += 2
            continue
        i += 2 + struct.unpack(">H", d[i + 2:i + 4])[0]
    return 0


def webp_width(p: pathlib.Path) -> int:
    """How wide the file on disk really is. 0 if it cannot be read.

    The check needs this because a picture served from ONE source has
    no `srcset` to inspect, and the filename is a hash. Comparing the
    served pixels against the intrinsic `width=` is the only way to
    see an UPSCALE — the gallery was asking 1600 of photographs 1100
    and 1200 wide, and the markup looked perfectly correct.
    """
    d = p.read_bytes()
    if d[:4] != b"RIFF" or d[8:12] != b"WEBP":
        return 0
    i, end = 12, len(d)
    while i + 8 <= end:
        tag = d[i:i + 4]
        n = struct.unpack("<I", d[i + 4:i + 8])[0]
        b = d[i + 8:i + 8 + n]
        if tag == b"VP8X":
            return (int.from_bytes(b[4:7], "little") & 0xFFFFFF) + 1
        if tag == b"VP8 ":
            return struct.unpack("<HH", b[6:10])[0] & 0x3FFF
        if tag == b"VP8L":
            return (struct.unpack("<I", b[1:5])[0] & 0x3FFF) + 1
        i += 8 + n + (n & 1)
    return 0


def _uncommented(src: str) -> str:
    """Python source with its `#` comments removed.

    A comment explaining that a list USED to be `("icon", "poster")` is
    not a list. Without this the check caught its own explanation.
    """
    return "\n".join(re.sub(r"#.*$", "", line) for line in src.splitlines())


def dangling(h: str) -> list[str]:
    """Every data-window on a page that has no dialog to open.

    The icon renders, the build is clean, and the click does nothing at
    all — which is why this is asserted on every page of every case
    rather than once. It is also what now proves folder windows are
    gone: nothing may point at one.
    """
    have = set(re.findall(r'<dialog[^>]*id="([^"]+)"', h))
    return [w for w in re.findall(r'data-window="([^"]+)"', h) if w not in have]


def case_top_level_navigates(d: pathlib.Path) -> list[tuple[str, bool]]:
    """A bureau on the HOME desk goes to its own page with its own wallpaper.

    The brief is explicit: "les dossiers comme DA ouvre une nouvelle page,
    comme un nouveau bureau". The home desk is also the one place the
    bandeau reaches, and the two have to agree.
    """
    p = d / "content" / "scenographie"
    p.mkdir()
    (p / "_index.md").write_text(FRONT.format(
        title="scenographie", extra='template = "section.html"\n'))
    q = p / "les-planches"
    q.mkdir()
    (q / "index.md").write_text(FRONT.format(title="les planches.pdf", extra=""))
    ok, log = build(d)
    h = page(d, "index.html")
    desk = re.search(r'<main class="desk".*?</main>', h, re.S)
    return [
        ("builds", ok),
        ("it is on the home desk", bool(desk) and "scenographie" in desk.group(0)),
        ("it navigates rather than opening a window",
         'data-window="folder-scenographie"' not in h),
        ("no folder window is built for it on the home desk",
         'id="folder-scenographie"' not in h),
        ("it is a link to its own desk",
         bool(re.search(r'<a class="icon"[^>]*href="[^"]*scenographie/"', h))),
        ("that desk exists and shows what is in it",
         "les planches.pdf" in page(d, "scenographie/index.html")),
        ("nothing on the home desk points at a window that is not there",
         dangling(h) == []),
    ]


def case_second_level_page(d: pathlib.Path) -> list[tuple[str, bool]]:
    """A folder INSIDE a bureau opens its own page, not a window.

    It used to open a little window listing its contents, on top of the
    bureau's wallpaper. Neither was asked for: "les dossiers ou certains
    elements ouvriront une nouvelle page qui presentera le projet de
    maniere tres simple". So a folder at that depth is a piece of work,
    and it gets the project page — title, description, photographs.
    """
    p = d / "content" / "un-autre-bureau" / "sous-dossier"
    p.mkdir()
    (p / "_index.md").write_text(
        FRONT.format(title="sous dossier", extra='template = "page.html"\n')
        + "Une description, deux lignes.\n", encoding="utf-8")
    shutil.copyfile(ROOT / "kit/photos/01-landscape-1800x1200.jpg", p / "01.jpg")
    shutil.copyfile(ROOT / "kit/photos/07-busy-1600x1000.jpg", p / "02.jpg")
    ok, log = build(d)
    desk = page(d, "un-autre-bureau/index.html")
    own = page(d, "un-autre-bureau/sous-dossier/index.html")
    return [
        ("builds", ok),
        ("no window is built for it on the bureau's desk",
         "win-folder" not in desk),
        ("and its icon does not try to open one",
         'data-window="folder-un-autre-bureau-sous-dossier"' not in desk),
        ("the icon is a plain link to its page, so it works without JavaScript",
         bool(re.search(r'href="[^"]*un-autre-bureau/sous-dossier/"', desk))),
        ("that page is the project page, not another desk",
         'class="project"' in own and '<main class="desk"' not in own),
        ("it carries no wallpaper", "--wallpaper" not in own),
        ("its description is on it", "Une description, deux lignes." in own),
        ("and its photographs are, every one of them at full width",
         own.count("proj-open") == 2 and "proj-pairs" not in own),
        ("no dangling window reference", dangling(desk) == []),
    ]


def case_three_deep(d: pathlib.Path) -> list[tuple[str, bool]]:
    """Depth has no floor any more, because nothing opens a window.

    There is no recursion in this template engine, which is why the old
    rule needed one: a window per desk, and the level below it had to
    navigate or be an icon wired to a dialog nobody built. Every folder
    under the home desk goes to its own page now, so the floor is gone —
    and what still has to hold is that no page at any depth points at a
    window that is not there.
    """
    p = d / "content" / "un"
    p.mkdir()
    (p / "_index.md").write_text(FRONT.format(
        title="un", extra='template = "section.html"\n'), encoding="utf-8")
    q = p / "deux"
    q.mkdir()
    (q / "_index.md").write_text(FRONT.format(
        title="deux", extra='template = "page.html"\n'), encoding="utf-8")
    r = q / "trois"
    r.mkdir()
    (r / "_index.md").write_text(FRONT.format(
        title="trois", extra='template = "page.html"\n'), encoding="utf-8")
    s = r / "projet"
    s.mkdir()
    (s / "index.md").write_text(FRONT.format(title="projet.pdf", extra=""),
                                encoding="utf-8")
    ok, log = build(d)
    un = page(d, "un/index.html")
    every = list((d / "public").rglob("*.html"))
    return [
        ("builds", ok),
        ("a folder on a bureau's desk opens a page, not a window",
         "win-folder" not in un and 'data-window="folder-un-deux"' not in un),
        ("and it is a plain link to that page", "un/deux/" in un),
        ("the folder below it is a page too, at whatever depth",
         'class="project"' in page(d, "un/deux/trois/index.html")),
        ("the project at the bottom still has its own page",
         "projet.pdf" in page(d, "un/deux/trois/projet/index.html")),
        ("no page anywhere has a dangling window reference",
         all(dangling(f.read_text(encoding="utf-8")) == [] for f in every)),
    ]


def case_what_a_file_does(d: pathlib.Path) -> list[tuple[str, bool]]:
    """One rule: a click shows you the thing.

    Whatever she called it, a project with a picture in it previews on the
    desk. The exceptions are the two that cannot work: a folder with a
    video is a film, and a folder with nothing to show has nothing to
    preview. `opens = "page"` is the one way to ask for the page instead.
    """
    base = d / "content" / "un-bureau"
    for name, title, extra, files in (
        ("une-image", "une image.png", "", ("01.jpg",)),
        ("un-dossier-pdf", "un dossier.pdf", "", ("01.jpg",)),
        ("sans-extension", "sans extension", "", ("01.jpg",)),
        ("plein-ecran", "plein ecran.png", 'opens = "page"\n', ("01.jpg",)),
        ("rien-a-voir", "rien a voir.txt", "", ()),
        ("un-clip", "un clip.png", "", ("01.jpg", "clip.mp4")),
    ):
        q = base / name
        q.mkdir()
        (q / "index.md").write_text(
            FRONT.format(title=title, extra=("[extra]\n" + extra) if extra else ""))
        for f in files:
            (q / f).write_bytes(
                b"\x00\x00\x00\x18ftypmp42" if f.endswith(".mp4")
                else (ROOT / "kit" / "photos" / "01-landscape-1800x1200.jpg").read_bytes())
    ok, log = build(d)
    h = page(d, "un-bureau/index.html")
    desk = re.search(r'<main class="desk".*?</main>', h, re.S)
    body = desk.group(0) if desk else ""

    found: dict[str, str] = {}
    for m in re.finditer(r'<a class="icon[^"]*"([^>]*)>', body):
        attrs = m.group(1)
        vt = re.search(r'data-vt="([^"]+)"', attrs)
        if vt is None:
            continue
        w = re.search(r'data-window="([^"]+)"', attrs)
        found[vt.group(1)] = w.group(1).split("-")[0] if w else "page"

    return [
        ("builds", ok),
        ("a .png previews", found.get("un-bureau-une-image") == "preview"),
        ("a .pdf previews too — the name does not decide this",
         found.get("un-bureau-un-dossier-pdf") == "preview"),
        ("no extension previews as well", found.get("un-bureau-sans-extension") == "preview"),
        ('opens = "page" goes straight to the page',
         found.get("un-bureau-plein-ecran") == "page"),
        ("a project with nothing to show navigates rather than opening an empty window",
         found.get("un-bureau-rien-a-voir") == "page"),
        ("a folder with a video is still a film", found.get("un-bureau-un-clip") == "film"),
        ("every window promised was built", dangling(h) == []),
    ]


def case_prune_keeps_what_the_site_asks_for(d: pathlib.Path) -> list[tuple[str, bool]]:
    """The deploy step deletes files. This is the net under it.

    tools/prune.py drops what the built site never requests. It runs
    between the build and the upload, so a prune that takes one file too
    many produces a site that builds, deploys, and is quietly missing a
    photograph. Everything here is about what must SURVIVE.
    """
    # A DOSSIER, because the url that frames one carries a fragment
    # (#toolbar=0&navpanes=0) and that is what broke this: prune matched
    # the url against the file on disk with the fragment still attached,
    # found nothing, and deleted a PDF the page frames. The check below
    # had its own copy of the same matching, with the same blind spot, so
    # it agreed.
    doc = d / "content" / "un-bureau" / "dossier"
    doc.mkdir()
    (doc / "index.md").write_text(FRONT.format(title="le dossier.pdf", extra=""))
    (doc / "dossier.pdf").write_bytes(TINY_PDF)
    # ITS PAGES, which is what the site shows for a dossier. Written as
    # plain PNGs rather than rasterised: pdftoppm is not on CI, and
    # what is being checked here is prune, not the drawing.
    shutil.copyfile(ROOT / "static/img/brand/youtube-white.png", doc / "page-01.png")

    ok, log = build(d)
    pub = d / "public"
    before = {p for p in pub.rglob("*") if p.is_file()}
    html_before = {p: p.read_bytes() for p in pub.rglob("*.html")}

    r = subprocess.run([sys.executable, "tools/prune.py"], cwd=d,
                       capture_output=True, text=True)
    after = {p for p in pub.rglob("*") if p.is_file()}

    MEDIA = filetypes.MEDIA
    on_disk = {str(p.relative_to(pub)) for p in after}
    broken = []
    for p in list(pub.rglob("*.html")) + list(pub.rglob("*.css")):
        txt = p.read_text(encoding="utf-8", errors="replace")
        urls = set(re.findall(r'(?:src|href)="([^"]+)"', txt))
        urls |= {m.group(1) for m in re.finditer(r'url\(\s*[\'"]?([^)\'"]+)', txt)}
        for m in re.finditer(r'srcset="([^"]+)"', txt):
            urls |= {b.strip().split(" ")[0] for b in m.group(1).split(",") if b.strip()}
        for u in urls:
            # fragment AND query — a url names a file, neither of them do
            tail = u.split("#")[0].split("?")[0]
            if pathlib.PurePosixPath(tail).suffix.lower() not in MEDIA:
                continue
            if not any(tail.endswith("/" + x) or tail == x for x in on_disk):
                broken.append(tail)

    survived = lambda frag: any(frag in str(p) for p in after)
    return [
        ("builds", ok),
        ("prune succeeds", r.returncode == 0),
        ("it actually removed something", len(after) < len(before)),
        ("every page is still there",
         len([p for p in after if p.suffix == ".html"]) == len(html_before)),
        ("and byte-for-byte unchanged",
         all(p.exists() and p.read_bytes() == b for p, b in html_before.items())),
        ("nothing the site asks for is missing", broken == []),
        ("the cursors survived — they are referenced only from CSS",
         survived("cursors/open.png") and survived("cursors/no.png")),
        ("the brand marks survived", survived("brand/youtube-white.png")),
        ("the images the pages actually load survived",
         any("processed_images" in str(p) for p in after)),
        ("what the image pipeline made was never even a candidate",
         "generated file(s) never considered" in r.stdout
         and " 0 generated" not in r.stdout),
        # REVERSED, and this is the third time this one has moved, so
        # the reason matters: a dossier is its PAGES now. Nothing on any
        # page references the PDF, so prune does not publish it — the
        # rule working, not failing. The pages themselves are ordinary
        # photographs and survive as any photograph does.
        ("a PDF nothing shows is not published",
         not survived("dossier/dossier.pdf")),
        # NOT `survived("dossier/page-01.png")`, which was tried: the page
        # loads the RESIZED copy out of processed_images, so the
        # colocated original is unreferenced and prune is right to drop
        # it. "the images the pages actually load survived" above is
        # the expectation that covers them.
    ]


def case_every_page_can_say_what_it_is(d: pathlib.Path) -> list[tuple[str, bool]]:
    """Headings and link names — the two things a screen reader needs.

    Both were missing and neither showed: the site had no <h1> anywhere,
    and every photograph in the gallery was a link called nothing. Nothing
    looks wrong either way, which is exactly why it stayed broken.
    """
    photo = (ROOT / "kit" / "photos" / "01-landscape-1800x1200.jpg").read_bytes()
    g = a_gallery(d)
    (g / "sans-alt.jpg").write_bytes(photo)
    # one WITH alt text, to prove the label is not doubled up
    # [extra.alt] is a sub-table of [extra], so it goes last, just before
    # the closing fence. This file has no body at all.
    idx = g / "_index.md"
    txt = idx.read_text(encoding="utf-8").rstrip()
    assert txt.endswith("+++"), "the gallery front matter is not shaped as expected"
    idx.write_text(txt[: -3] + '[extra.alt]\n"01.jpg" = "Une description."\n+++\n',
                   encoding="utf-8")
    a_project(d, "un-bureau", "un-titre", title="un titre.jpeg")
    ok, log = build(d)
    pages = list((d / "public").rglob("*.html"))
    gal = page(d, "une-galerie/index.html")
    unnamed = [a for a in re.findall(r'<a\b[^>]*>(?:\s*<img[^>]*>\s*)*</a>', gal)
               if "aria-label" not in a and not re.search(r'alt="[^"]+"', a)]
    described = re.search(r'<a class="shot"[^>]*>\s*<img[^>]*alt="Une description\."', gal, re.S)
    return [
        ("builds", ok),
        ("every page has an h1",
         all(re.search(r"<h1\b", p.read_text(encoding='utf-8')) for p in pages)),
        ("a project page's h1 is its title",
         bool(re.search(r'<h1[^>]*>un titre\.jpeg</h1>',
                        page(d, "un-bureau/un-titre/index.html")))),
        ("a desk's h1 is the bureau's name",
         bool(re.search(r'<h1[^>]*>un bureau</h1>', page(d, "un-bureau/index.html")))),
        ("no photograph in the gallery is a link called nothing", unnamed == []),
        ("where she wrote alt text, the photograph speaks for itself",
         bool(described) and 'aria-label' not in described.group(0)),
    ]


def case_about_is_a_screen(d: pathlib.Path) -> list[tuple[str, bool]]:
    """about me.txt opens at a size worth reading, and shows her words.

    The text comes from the body of the home page's own content file. If
    that ever stops being passed in, the window still opens, still looks
    right, and is empty — which nobody notices until a visitor does.
    """
    home = d / "content" / "_index.md"
    t = home.read_text(encoding="utf-8")
    home.write_text(t.replace("Texte de présentation à venir.",
                              "Je suis directrice artistique. MARQUEUR-ABOUT."))
    # A PORTRAIT, the way every other colocated file works: a file called
    # about.* beside _index.md, nothing declared. One file for both
    # languages, so the English window has to find it too — a translated
    # section reports its assets under /en/, and reaching for a file that
    # was never there is how the wallpaper broke twice.
    shutil.copyfile(ROOT / "kit/photos/01-landscape-1800x1200.jpg",
                    d / "content" / "about.jpg")
    ok, log = build(d)
    h = page(d, "index.html")
    win = re.search(r'<dialog class="win win-about"[^>]*id="about"[^>]*>.*?</dialog>', h, re.S)
    en = re.search(r'<dialog class="win win-about"[^>]*id="about"[^>]*>.*?</dialog>',
                   page(d, "en/index.html"), re.S)

    # Captured BEFORE the photograph is taken away below — a page()
    # call inside an expectation reads the tree as it is at return
    # time, which is the bare state, not this one.
    en_home = page(d, "en/index.html")

    # AND THE STATE BEFORE SHE HAS GIVEN ONE. Take the photograph away
    # and build again: the desk falls back to the drawn icon, and the
    # window — which never held it — is unchanged.
    (d / "content" / "about.jpg").unlink()
    build(d)
    bare = page(d, "index.html")
    m = re.search(r'<a class="icon"[^>]*data-vt="about-me-txt"[^>]*>.*?'
                  r'<img[^>]*src="([^"]+)"', bare, re.S)
    gone_icon = m.group(1) if m else ""
    gone_win = re.search(r'<dialog class="win win-about"[^>]*id="about"[^>]*>.*?</dialog>',
                         bare, re.S)
    gone_sheet = bool(gone_win) and "about-sheet" in gone_win.group(0)

    return [
        ("builds", ok),
        ("it opens as a screen rather than a dialog box", bool(win)),
        ("its body is the one that holds its size when the text is short",
         bool(win) and "about-body" in win.group(0)),
        ("the icon on the desk opens it", 'data-window="about"' in h),
        ("her text is actually in it",
         bool(win) and "MARQUEUR-ABOUT" in win.group(0)),
        ("the English desk has its own, with the English text",
         bool(en) and "MARQUEUR-ABOUT" not in en.group(0)),
        # REVERSED, DELIBERATELY. This used to assert the portrait was
        # IN the window and emphatically NOT on the desk. It is the
        # other way round now: `about me.txt` is a .txt, so the window
        # is her words and the four buttons, and the photograph is what
        # the desk wears. The old expectations are rewritten rather than
        # deleted, so the reversal is visible to whoever reads this next.
        ("the window shows no picture", bool(win) and "<img" not in win.group(0)),
        ("it is her words and the buttons",
         bool(win) and "about-sheet" in win.group(0)
                   and "sheet-tools" in win.group(0)),
        ("the desk wears her photograph",
         bool(re.search(r'<a class="icon"[^>]*data-vt="about-me-txt"[^>]*>'
                        r'.*?<img[^>]*src="[^"]*about\.', h, re.S))),
        ("the English desk wears it too",
         bool(re.search(r'<a class="icon"[^>]*data-vt="about-me-txt"[^>]*>'
                        r'.*?<img[^>]*src="[^"]*about\.',
                        en_home, re.S))),
        ("and does not reach for it under /en/, where it is not",
         "/en/about." not in en_home),
    ]


def case_a_film_wears_its_own_frame(d: pathlib.Path) -> list[tuple[str, bool]]:
    """A film with an affiche and nothing else wears the affiche.

    "How come the preview of a video is not the original image of the
    video?" The panel writes `poster.*` from the film's first frame now,
    and this is the half that has to be true for that to be worth
    anything: the engine has to USE it — as the desk icon, as the
    window's poster, and on the page — for a project that has no
    photographs at all.

    The rule it leans on is in _icon.html: a project is its own first
    picture. `poster` is not one of the project's photographs (it is
    SPOKEN_FOR, so it never appears among them) but it IS a picture in
    the folder, and that is what makes this work.
    """
    bureau = d / "content" / "un-bureau"
    film = bureau / "clip-sans-photo"
    film.mkdir()
    (film / "index.md").write_text(FRONT.format(title="un film.mov", extra=""))
    (film / "index.en.md").write_text(FRONT.format(title="a film.mov", extra=""))
    shutil.copyfile(ROOT / "kit/films/clip-3s.mp4", film / "film.mp4")
    shutil.copyfile(ROOT / "kit/films/affiche-1600x900.jpg", film / "poster.jpg")

    ok, log = build(d)
    desk = page(d, "un-bureau/index.html")
    icons = re.findall(r'<a class="icon".*?</a>', desk, re.S)
    mine = next((i for i in icons if 'data-vt="un-bureau-clip-sans-photo"' in i), "")
    win = re.search(r'<dialog class="win win-film"[^>]*id="film-un-bureau-clip-sans-photo"[^>]*>.*?</dialog>',
                    desk, re.S)
    inner = page(d, "un-bureau/clip-sans-photo/index.html")
    return [
        ("builds", ok),
        ("the film has an icon on the desk", bool(mine)),
        ("and it is the affiche, not a drawn film strip",
         "processed_images" in mine and "movie.svg" not in mine),
        ("clicking it opens the film window", 'data-window="film-un-bureau-clip-sans-photo"' in mine),
        ("the window exists to be opened", bool(win)),
        ("and shows the frame before anything is played",
         bool(win) and "poster=" in win.group(0)),
        ("the page shows it too",
         "poster=" in inner and "<video" in inner),
        ("and the affiche is not ALSO one of the project's photographs",
         len(re.findall(r'<figure class="proj-fig"', inner)) == 0),
    ]


def case_a_document_is_shown(d: pathlib.Path) -> list[tuple[str, bool]]:
    """A PDF is SHOWN, in its own page, and never offered as a download.

    The engine could not display one at all: a .pdf in a project folder
    was copied to the build and referenced by nothing. The panel offered
    to make "un document", which produced a project named X.pdf and then
    asked for photographs.

    Two of them here, because the hard one is the brochure that also has
    a cover: the cover must be the ICON and the dossier must be what the
    click opens. Previewing the cover and never showing the document is
    exactly the medley this is meant to end.
    """
    bureau = d / "content" / "un-bureau"
    plain = bureau / "dossier-nu"
    plain.mkdir()
    (plain / "index.md").write_text(FRONT.format(title="le dossier.pdf", extra=""))
    (plain / "dossier.pdf").write_bytes(TINY_PDF)

    # ITS PAGES, as `pages_of` writes them. Plain PNGs rather than
    # rasterised, because pdftoppm is not on CI and what is checked
    # here is the TEMPLATE given a dossier's pages, not the drawing of
    # them — verbs' own suite checks the drawing, where pdftoppm is.
    for n in ("page-01.png", "page-02.png"):
        shutil.copyfile(ROOT / "static/img/brand/youtube-white.png", plain / n)

    cover = bureau / "dossier-couverture"
    cover.mkdir()
    (cover / "index.md").write_text(FRONT.format(title="grocery.pdf", extra=""))
    (cover / "grocery.pdf").write_bytes(TINY_PDF)
    shutil.copyfile(ROOT / "kit/photos/01-landscape-1800x1200.jpg", cover / "01.jpg")
    # AND ITS PAGES, so this fixture is the combination that used to be
    # impossible: a dossier AND her own photographs in one project. The
    # pages were named `01.png` and took her pictures' names; under
    # `page-NN` they cannot, so the page shows her photograph full
    # width and the dossier beside it.
    shutil.copyfile(ROOT / "static/img/brand/youtube-white.png",
                    cover / "page-01.png")

    # A PDF WITH NO PAGES BESIDE IT — poppler missing on the machine
    # that dropped it, or a file nobody ran through the panel. The page
    # must show nothing rather than a reader or a broken picture.
    bare = bureau / "dossier-sans-pages"
    bare.mkdir()
    (bare / "index.md").write_text(FRONT.format(title="nu.pdf", extra=""))
    (bare / "nu.pdf").write_bytes(TINY_PDF)

    ok, log = build(d)
    desk = page(d, "un-bureau/index.html")
    nu = page(d, "un-bureau/dossier-nu/index.html")
    cv = page(d, "un-bureau/dossier-couverture/index.html")
    sans = page(d, "un-bureau/dossier-sans-pages/index.html")
    icons = re.findall(r'<a class="icon".*?</a>', desk, re.S)
    icon_of = lambda slug: next(
        (i for i in icons if 'data-vt="{}"'.format(slug) in i), "")

    # Nothing anywhere may LINK to the file — that is the download.
    links = re.findall(r'<a [^>]*href="[^"]*\.pdf[^"]*"', desk + nu + cv + sans)
    css = (d / "static" / "css" / "site.css").read_text(encoding="utf-8")
    # WITHOUT THE MEDIA QUERIES, for the bound below. A first version
    # searched the whole file for `.doc-scroll { … max-height }` and
    # found the PHONE rule — so deleting the desktop bound entirely
    # left the expectation passing.
    plain_css = re.sub(r"@media[^{]*\{(?:[^{}]|\{[^{}]*\})*\}", "", css)

    return [
        ("builds", ok),
            # A DOSSIER IS ITS PAGES. 2026-11-14, fourth attempt and the
        # one she described: *the pdf displays on scroll on front
        # without the pdf reader, and even in firefox.*
        #
        # A browser cannot show a PDF without its viewer, so the PDF
        # stopped being what the page shows. verbs.pages_of rasterises
        # it on the way in and writes `page-NN.png` — a RESERVED
        # prefix, so they are never mistaken for her photographs — and
        # the page gives the dossier ONE figure where a photograph
        # would be, bounded in height, its pages scrolling inside it.
        #
        # Four shapes were tried and rejected: a framed reader, a
        # frameless reader, a cover opening the browser's viewer full
        # screen, and a grid of miniatures that replaced her
        # photographs' own display. The last was the worst: it broke
        # something that was already right.
        ("no page puts a PDF reader inside itself",
         "<iframe" not in nu and "<object" not in nu and "<embed" not in nu),
        ("and the CSP still refuses the other two, so that stays true",
         "object-src 'none'" in nu),
        ("the dossier is ONE figure, where a photograph would be",
         nu.count('class="proj-open proj-doc"') == 1),
        # NOT SCROLLABLE ON THE PAGE. It is one picture there — its
        # first page — and the dimension comes from `.proj-open img`,
        # which her photographs use. A box that scrolled in place came
        # out a narrow tall sliver on a page of wide photographs, and
        # a document is not read in a sliver.
        ("and on the page it is one picture, not a scroller",
         "doc-scroll" not in re.search(
             r'class="proj-open proj-doc".*?</figure>', nu, re.S).group(0)),
        ("its size is a photograph's, taken from the same rule",
         bool(re.search(r"\.proj-open img\s*\{[^}]*max-height", plain_css))
         and not re.search(r"\.proj-doc img\s*\{[^}]*(max-)?height", plain_css)),
        ("clicking it is what opens the dossier",
         'href="#dossier-un-bureau-dossier-nu"' in nu
         and 'id="dossier-un-bureau-dossier-nu"' in nu),
        # AND IT SCROLLS IN THE POP-FRONT, which is the frameless
        # full-screen dialog a photograph on a desk opens into.
        ("the pop-front is that frameless window, not one of its own",
         'class="win win-preview win-dossier"' in nu),
        ("every page of it is in there",
         len(re.findall(r"<img", re.search(
             r'class="doc-scroll"[^>]*>.*?</div>', nu, re.S).group(0))) == 2),
        ("and none of them is a photograph of hers on the page",
         nu.count('<figure class="proj-open">') == 0),
        ("it scrolls in there, filling the screen it was given",
         bool(re.search(r"\.doc-scroll\s*\{[^}]*overflow-y:\s*auto", plain_css))
         and bool(re.search(r"\.doc-scroll\s*\{[^}]*height:\s*100%", plain_css))),
        ("and reaching its end does not scroll the page behind it",
         bool(re.search(r"\.doc-scroll\s*\{[^}]*overscroll-behavior:\s*contain", plain_css))),
        ("a keyboard can reach the scroller, which it must be able to",
         'class="doc-scroll" tabindex="0"' in nu),
        ("nothing on the page points at the PDF at all",
         re.search(r'(?:src|href)="[^"]*\.pdf', nu) is None),
        ("nothing links to the file, so nothing offers to download it",
         links == []),
        ("nor asks for one with a download attribute",
         "download" not in re.sub(r'<img[^>]*>', '', nu)),
        ("its icon goes to its page rather than opening a window",
         bool(icon_of("un-bureau-dossier-nu"))
         and "data-window" not in icon_of("un-bureau-dossier-nu")),
        ("and no dialog was rendered for it either",
         'id="preview-un-bureau-dossier-nu"' not in desk),
        # the brochure WITH a cover — the one that used to go wrong
        ("a dossier with a cover still goes to its page",
         bool(icon_of("un-bureau-dossier-couverture"))
         and "data-window" not in icon_of("un-bureau-dossier-couverture")),
        ("and no preview dialog is left behind for it",
         'id="preview-un-bureau-dossier-couverture"' not in desk),
        ("but the cover is what the icon looks like",
         "processed_images" in icon_of("un-bureau-dossier-couverture")),
        ("a project with a PDF and her own photographs shows both",
         cv.count('<figure class="proj-open">') == 1
         and cv.count('class="proj-open proj-doc"') == 1),
        # NOT A LINK, which is what a download is. `links` above is the
        # same test over all three pages; this one is about `download`,
        # and <img> is stripped first because `decoding` is not it.
        ("and offers no way to save it",
         "download" not in re.sub(r'<img[^>]*>', '', cv)),
    ]


def case_the_gallery_is_a_dark_room(d: pathlib.Path) -> list[tuple[str, bool]]:
    """What a gallery looks like, and what it costs to arrive at.

    BOTH OF THESE WENT UNNOTICED by every suite when audit 3 broke
    them on purpose: the ground turned white, and twelve full-size
    photographs loaded at once, and all five suites plus the build
    stayed green. The gallery had checks for what it CONTAINS — every
    photograph opens, the order is hers, a description reaches the
    page — and none at all for what it IS.

    See specs/the-audit.md: a mutation sweep is what found them.
    """
    a_gallery(d)
    ok, log = build(d)
    h = page(d, "une-galerie/index.html")
    css = (d / "static" / "css" / "site.css").read_text(encoding="utf-8")
    bare = re.sub(r"/\*.*?\*/", " ", css, flags=re.S)
    # EVERY RULE FOR IT, not the first. `body.gallery` appears three
    # times — the scrim, the --ground token, and the ground itself —
    # and a `re.search` stops at whichever comes first in the file.
    ground = "".join(m.group(1) for m in
                     re.finditer(r"body\.gallery\s*\{([^}]*)\}", bare))
    shots = re.findall(r'<a class="shot"[^>]*>\s*<img([^>]*)>', h, re.S)
    big = re.findall(r'win-shot.*?<img([^>]*)>', h, re.S)
    return [
        ("builds", ok),
        ("the gallery has its photographs", len(shots) == 12,
         "{} shots".format(len(shots))),
        # A DARK ROOM, which is her brief and the whole of what the
        # page is.
        ("it is a dark room, not a white page",
         "background: #0d0b0a" in ground),
        # AND WHAT ARRIVING COSTS. Twelve originals at once on a phone
        # is the difference between a page that opens and one that
        # does not, and `loading="lazy"` is all that prevents it.
        ("every photograph in the grid waits to be scrolled to",
         bool(shots) and all('loading="lazy"' in s for s in shots)),
        ("and the big one behind each window waits too",
         bool(big) and all('loading="lazy"' in s for s in big)),
    ]


def case_gallery_photographs_open(d: pathlib.Path) -> list[tuple[str, bool]]:
    """Every photograph in the gallery opens, and opens its OWN window.

    Two windows sharing an id, or a link pointing at one that was never
    rendered, both build perfectly and both end in a click that does
    nothing — and in a gallery that is every photograph after the first.
    """
    photo = (ROOT / "kit" / "photos" / "01-landscape-1800x1200.jpg").read_bytes()
    g = a_gallery(d)
    # two names that slugify close to each other, plus one already there
    (g / "Vue 13.JPG").write_bytes(photo)
    (g / "vue-13.jpg").write_bytes(photo)
    ok, log = build(d)
    h = page(d, "une-galerie/index.html")
    links = re.findall(r'<a class="shot"[^>]*href="#([^"]+)"', h)
    ids = re.findall(r'<dialog[^>]*id="(shot-[^"]+)"', h)
    imgs = len(re.findall(r'<a class="shot"[^>]*>\s*<img', h))
    return [
        ("builds", ok),
        ("every photograph is a link", len(links) > 0 and imgs == len(links)),
        ("every link has a window to open", set(links) <= set(ids)),
        ("one window per photograph", len(ids) == len(links)),
        ("no two photographs share a window id", len(ids) == len(set(ids))),
        ("the large file is lazy, so a closed window costs nothing",
         all('loading="lazy"' in m for m in
             re.findall(r'<dialog[^>]*class="[^"]*win-shot[^"]*"[^>]*>.*?</dialog>', h, re.S))),
        ("a capitalised extension is a photograph too", "Vue 13.JPG" in h),
    ]


def case_the_project_page_is_a_column(d: pathlib.Path) -> list[tuple[str, bool]]:
    """Every page on a desk is the same page.

    THIS CASE IS REVERSED. It asserted the prototype's rhythm — one
    photograph full width, then pairs with cream around them — against
    a subfolder's plain column, and the difference was invisible from
    the desk: `grocery list` and `maison cosette` are two icons side by
    side that gave two different pages.

    2026-11-13, from the client via Bernardo: everything on DA and
    graphic design is one class, and anything that goes to a page goes
    to THAT page. A photo still opens in place and a video still plays
    in its window — what changed is only what a page looks like.

    The pairs container is gone with the rhythm, and the flag that
    opened and closed it inside the loop with it. That flag was the
    reason for half this case: there are no macros in this engine, so
    an unclosed <div> was one missed branch away. The balance check
    stays anyway — it costs nothing and the template still has
    containers.
    """
    photo = (ROOT / "kit" / "photos" / "01-landscape-1800x1200.jpg").read_bytes()
    base = d / "content" / "un-bureau"
    for name, n in (("une-seule", 1), ("quatre", 4), ("aucune", 0)):
        q = base / name
        q.mkdir()
        (q / "index.md").write_text(FRONT.format(title=f"{name}.jpg", extra=""))
        for i in range(1, n + 1):
            (q / f"{i:02d}.jpg").write_bytes(photo)
    ok, log = build(d)

    def main_of(rel: str) -> str:
        m = re.search(r'<main class="proj".*?</main>', page(d, rel), re.S)
        return m.group(0) if m else ""

    one, four, none = main_of("un-bureau/une-seule/index.html"), main_of("un-bureau/quatre/index.html"), main_of("un-bureau/aucune/index.html")

    def balanced(s: str) -> bool:
        return len(re.findall(r"<div\b", s)) == len(re.findall(r"</div>", s))

    return [
        ("builds", ok),
        ("every photograph takes the whole width",
         four.count('class="proj-open"') == 4),
        ("and none of them is half a page",
         "proj-pairs" not in four and "proj-fig" not in four),
        ("a project of one photograph is the same page as a project of four",
         one.count('class="proj-open"') == 1 and "proj-pairs" not in one),
        ("every container the template opens is closed",
         all(balanced(s) for s in (one, four, none))),
        ("a project with no photographs still renders its text",
         "Un texte." in none),
        # STILL ONE EAGER IMAGE. Nine photographs all marked urgent is
        # the same as none marked urgent, and that is how the subfolder
        # page became the heaviest on the site. The rhythm went; the
        # rule that only the top one is urgent did not.
        ("only the first image is fetched eagerly, however many there are",
         four.count('fetchpriority="high"') == 1
         and four.count('loading="lazy"') == 3),
        ("and every one of them asks for the full width",
         four.count('sizes="100vw"') == 4),
        ("every photograph still carries its real proportions",
         len(re.findall(r'<img[^>]*width="\d+" height="\d+"', four)) == 4),
    ]


def case_icon_is_the_work(d: pathlib.Path) -> list[tuple[str, bool]]:
    """A project wears its own first photograph.

    The prototype has no generic icons anywhere — every one is the work.
    Nothing should have to be drawn or named for that to be true, so the
    first picture in the folder is the icon unless she says otherwise.
    """
    photo = (ROOT / "kit" / "photos" / "01-landscape-1800x1200.jpg").read_bytes()
    base = d / "content" / "un-bureau"
    for name, files in (
        ("par-defaut", ("01.jpg", "02.jpg")),
        ("choisie", ("icon.png", "01.jpg")),
        ("sans-image", ()),
    ):
        q = base / name
        q.mkdir()
        (q / "index.md").write_text(FRONT.format(title=f"{name}.jpg", extra=""))
        for f in files:
            (q / f).write_bytes(photo)
    a_folder(d)                  # and a folder of ours, to wear a folder
    ok, log = build(d)
    h = page(d, "un-bureau/index.html")

    def img_of(slug: str) -> str:
        m = re.search(r'<a class="icon[^"]*"[^>]*data-vt="' + re.escape(slug)
                      + r'"[^>]*>\s*(<img[^>]*>)', h, re.S)
        return m.group(1) if m else ""

    first, chosen, bare = img_of("un-bureau-par-defaut"), img_of("un-bureau-choisie"), img_of("un-bureau-sans-image")
    return [
        ("builds", ok),
        ("the first photograph becomes the icon",
         "is-photo" in first and "/icons/" not in first),
        ("it carries the real proportions, so nothing reflows",
         bool(re.search(r'width="\d+" height="\d+"', first))
         and 'width="160" height="160"' not in first),
        ("an icon.* in the folder wins over it", "icon" in chosen),
        # REVERSED, DELIBERATELY. This asserted that a dropped icon is
        # NOT a photograph — it was treated as one of our drawn
        # symbols, so it got none of a photograph's treatment and was
        # rendered at a square 160×160 whatever shape it really was.
        # A file SHE dropped is her work. Only a drawn `.svg` is a
        # symbol now.
        ("and it is her work, so it is treated as a photograph",
         "is-photo" in chosen),
        ("measured rather than assumed to be square",
         'width="160" height="160"' not in chosen),
        ("that icon is not also shown among the project's photographs",
         "icon.png" not in page(d, "un-bureau/choisie/index.html")),
        # NOTHING DRAWS AN ICON FOR THE HOME DESK. It is the root page,
        # not a thing sitting on a surface — so a file called `icon.*`
        # beside `content/_index.md` is read by nobody. The panel used
        # to offer it one; the verb now refuses, and this is the fact
        # behind that refusal.
        ("nothing draws an icon for the home desk, anywhere on the site",
         not any('data-vt=""' in f.read_text(encoding="utf-8")
                 for f in (d / "public").rglob("*.html"))),
        # THE CONTROL: the slug would be empty for the home desk and is
        # non-empty for everything else, so this says "no icon for the
        # root" rather than "no icons at all".
        ("while the things on a desk are all drawn with one",
         len(re.findall(r'data-vt="[^"]+"', h)) >= 3),
        ("a project with no images falls back to a drawn icon",
         "/icons/" in bare and "is-photo" not in bare),
        # A FOLDER OF OURS. This named `da-maison-cosette`, a folder of
        # hers that has children today — the rule is that a folder
        # wears a folder whatever is inside it.
        ("a folder still looks like a folder",
         "/icons/folder" in img_of("un-bureau-un-dossier"),
         img_of("un-bureau-un-dossier")),
    ]


def case_a_film_can_ask_for_its_page(d: pathlib.Path) -> list[tuple[str, bool]]:
    """`opens = "page"` means the same thing on every kind of project.

    It used to be tested below the video check, so it was the one
    override that silently did nothing on the one kind of project most
    likely to want a page — a film with a lot to say about it. And the
    page it would have reached did not show the film at all, which is
    also what a visitor with no JavaScript has always been given.
    """
    photo = (ROOT / "kit" / "photos" / "01-landscape-1800x1200.jpg").read_bytes()
    base = d / "content" / "un-bureau"
    for name, extra in (("film-page", 'opens = "page"\n'), ("film-normal", "")):
        q = base / name
        q.mkdir()
        (q / "index.md").write_text(
            FRONT.format(title=f"{name}.mov", extra=("[extra]\n" + extra) if extra else ""))
        (q / "01.jpg").write_bytes(photo)
        (q / "poster.jpg").write_bytes(photo)
        (q / "clip.mp4").write_bytes(b"\x00\x00\x00\x18ftypmp42")
    ok, log = build(d)
    desk = page(d, "un-bureau/index.html")
    opened = dict()
    for m in re.finditer(r'<a class="icon[^"]*"([^>]*)>', desk):
        vt = re.search(r'data-vt="([^"]+)"', m.group(1))
        w = re.search(r'data-window="([^"]+)"', m.group(1))
        if vt:
            opened[vt.group(1)] = w.group(1) if w else "page"
    page_html = page(d, "un-bureau/film-page/index.html")
    normal_html = page(d, "un-bureau/film-normal/index.html")
    main = re.search(r'<main class="proj".*?</main>', page_html, re.S)
    return [
        ("builds", ok),
        ('opens = "page" sends a film to its page', opened.get("un-bureau-film-page") == "page"),
        ("a film without it still opens as a film",
         opened.get("un-bureau-film-normal", "").startswith("film-")),
        ("no film window is built for the one nobody will open",
         'id="film-un-bureau-film-page"' not in desk),
        ("and one still is for the other", 'id="film-un-bureau-film-normal"' in desk),
        ("the page it reaches actually shows the film",
         bool(main) and "<video" in main.group(0)),
        # One photograph under the film, and it is 01.jpg: `poster.jpg`
        # is the film's still, so rendering it again below would be the
        # same frame twice. It was counted as a PAIRED figure until the
        # page became one column; the count is what matters, not which
        # container it landed in.
        ("the film's own still is its poster, not a photograph underneath it",
         bool(main) and "poster=" in main.group(0)
         and main.group(0).count('class="proj-open"') == 1),
        ("a film page works without JavaScript too — the video is in the page",
         "<video" in normal_html),
        ("nothing dangles", dangling(desk) == []),
    ]


def case_only_the_opener_is_urgent(d: pathlib.Path) -> list[tuple[str, bool]]:
    """One photograph is fetched first. The rest wait their turn.

    The opener branch carries `loading="eager" fetchpriority="high"`
    because it was written for ONE picture: the first on the page,
    worth having before anything else. When a subfolder page became one
    column, every photograph started taking that branch — nine of them
    arrived marked `high`, which tells a browser nothing is urgent
    because everything is. That page was 544 KB on arrival, the
    heaviest on the site, on the device this work is about.
    """
    folder = d / "content" / "un-bureau" / "une-serie"
    folder.mkdir()
    (folder / "_index.md").write_text(FRONT.format(
        title="une série", extra='template = "page.html"\n'), encoding="utf-8")
    for n in ("01.jpg", "02.jpg", "03.jpg", "04.jpg"):
        shutil.copyfile(ROOT / "kit/photos/01-landscape-1800x1200.jpg", folder / n)
    ok, log = build(d)
    html = page(d, "un-bureau/une-serie/index.html")
    # ONLY THE WORK. The dock's social marks are images too, and
    # counting them made "the rest wait" assert a number that had
    # nothing to do with her photographs.
    work = re.search(r'<main class="proj".*?</main>', html, re.S)
    tags = re.findall(r"<img[^>]*>", work.group(0) if work else "")
    eager = [x for x in tags if 'loading="lazy"' not in x]
    return [
        ("builds", ok),
        ("all four photographs are on the page", html.count("proj-open") == 4),
        ("exactly one of them is fetched eagerly", len(eager) == 1),
        ("and only that one is called urgent",
         sum('fetchpriority="high"' in x for x in tags) == 1),
        ("the rest wait", sum('loading="lazy"' in x for x in tags) == 3),
    ]


def case_one_list_of_what_is_not_her_work(d: pathlib.Path) -> list[tuple[str, bool]]:
    """`icon`, `poster`, `wallpaper` are named once, not five times.

    This was written out in five templates with THREE different
    answers: a preview did not skip `wallpaper`, the gallery did not
    skip `poster`. So a folder's wallpaper could appear inside a
    preview of her work, and a film's still inside the gallery.

    `_icon.html` is the one deliberate exception and it is checked for
    separately: it is choosing a FACE rather than listing her work, and
    a film's poster is exactly the right face. Excluding it there would
    send every film back to a drawn symbol.
    """
    conf = (d / "config.toml").read_text(encoding="utf-8")
    tpl = {f.name: f.read_text(encoding="utf-8")
           for f in (d / "templates").glob("*.html")}
    listing = ("page.html", "selection.html", "_preview.html", "gallery.html")
    hardcoded = [n for n, s in tpl.items()
                 if n != "_icon.html"
                 and re.search(r'!=\s*"(poster|wallpaper)"', s)]
    a_film(d)                    # a film of ours, wearing its affiche
    ok, log = build(d)
    desk = page(d, "un-bureau/index.html")
    return [
        ("builds", ok),
        ("the list exists where the other file types already live",
         "not_photographs" in conf),
        ("every template that lists her work reads it",
         all("not_photographs" in tpl[n] for n in listing)),
        ("and none of them still names the files by hand", hardcoded == []),
        ("the icon chooser is the exception, and says why",
         "_icon.html" in tpl and "not_photographs" in tpl["_icon.html"]),
        # A FILM OF OURS, with the affiche that is its face. This
        # named `junes-cry`, which is one of the demo films and is
        # among the first things she will throw away.
        ("so a film still wears its own poster on the desk",
         bool(re.search(r'<a class="icon"[^>]*un-film[^>]*>.*?<img'
                        r'[^>]*poster', desk, re.S)),
         desk[:0]),
    ]


def case_about_has_a_face(d: pathlib.Path) -> list[tuple[str, bool]]:
    """`about me.txt` shows a portrait, as the prototype does.

    The template looked for `about.*`, the stylesheet styled the
    polaroid, and no such file existed — so a built feature was
    invisible and the window was prose alone.

    It is DRAWN rather than fetched. Every other placeholder here comes
    from a random seed, and the one thing a portrait slot would draw is
    a stranger's face: exactly what the hand-picked seeds in
    placeholders.py exist to keep off a client's demo.
    """
    ok, log = build(d)
    home = page(d, "index.html")
    win = re.search(r'<dialog class="win win-about".*?</dialog>', home, re.S)
    inside = win.group(0) if win else ""
    return [
        ("builds", ok),
        # THE PHOTOGRAPH IS THE ICON, NOT THE WINDOW. `about me.txt` is
        # a .txt and a .txt is words: the window shows her text and the
        # four buttons, and her portrait is what the desk wears.
        ("the window shows no picture at all", "<img" not in inside),
        ("her words are in it", "<p>" in inside),
        ("and the buttons above them", "sheet-tools" in inside),
        ("the desk wears her photograph instead",
         bool(re.search(r'<a class="icon"[^>]*data-vt="about-me-txt"[^>]*>'
                        r'.*?<img[^>]*src="[^"]*about\.', home, re.S))),
    ]


def case_a_photograph_has_no_close_box(d: pathlib.Path) -> list[tuple[str, bool]]:
    """The gallery's photograph lost its cross and is still dismissible.

    Taking a close box off a window is only safe because something else
    closes it. Two things do: Escape, which a modal dialog handles
    itself, and a tap anywhere off the picture, which desk.ts wires for
    every `.win-preview` — and this dialog carries that class.

    So this asserts the pair. A change that removed the cross AND the
    class, or the cross AND the handler, would leave a visitor on a
    phone holding a photograph with no way out and no keyboard to press
    Escape with. That is a trap, not a window.

    The bar and the file's name stay on purpose, to be looked at.
    """
    a_gallery(d)                 # photographs of ours to open
    ok, log = build(d)
    html = page(d, "une-galerie/index.html")
    shot = re.search(r'<dialog class="win win-preview win-shot".*?</dialog>',
                     html, re.S)
    inside = shot.group(0) if shot else ""
    desk_js = (ROOT / "src" / "desk.ts").read_text(encoding="utf-8")
    css = re.sub(r"/\*.*?\*/", " ",
                 (d / "static" / "css" / "site.css").read_text(encoding="utf-8"),
                 flags=re.S)
    rules = {}
    for sel, body in re.findall(r"([^{}]+)\{([^{}]*)\}", css):
        rules.setdefault(sel.strip(), []).append(body)
    shot_body = rules.get(".win-shot .preview-body", [])

    return [
        ("builds", ok),
        ("the gallery still opens a photograph in a window", bool(shot)),
        ("there is no close box on it",
         inside != "" and "<button" not in inside),
        ("the bar and the file's name are still there",
         "<div class=\"win-bar\">" in inside
         and bool(re.search(r"<span>[^<]+\.\w+</span>", inside))),
        ("it is a preview, which is the class that closes on a tap off it",
         'class="win win-preview win-shot"' in inside),
        ("and that handler really exists, so the class means something",
         '.win-preview' in desk_js and "win.close()" in desk_js),
        # NO BLACK FRAME. Two things drew one: a dark ground behind the
        # picture and `.win-body`'s padding holding it off its own
        # edges. The blue band stays — she asked for it by name.
        ("the picture sits on nothing, not on a dark mount",
         not any(re.search(r"background:\s*#0", b) for b in shot_body)),
        ("and nothing holds it away from its own edges",
         any("padding: 0" in b for b in shot_body)),
        ("the band takes its share and the picture takes the rest",
         any("minmax(0, 1fr)" in b for b in rules.get(".win-shot", []))),
        # CLICKING A PHOTOGRAPH GIVES YOU THE PHOTOGRAPH, NOT A
        # SCROLLBAR. Two earlier attempts bounded it with percentages
        # and both failed the same way: inside a grid whose rows are
        # sized by their content, `max-height: 100%` asks the box how
        # tall it is and the box answers "as tall as the picture". The
        # picture kept its size and `overflow-y: auto` turned that into
        # a scrollbar.
        ("the box takes the row it was given rather than its contents",
         any("align-self: stretch" in b for b in shot_body)),
        ("it never scrolls — a picture is not a document",
         any("overflow: hidden" in b for b in shot_body)),
        ("the picture is bounded by the room, in both directions",
         any("max-width: 100%" in b and "max-height: 100%" in b
             for b in rules.get(".win-shot .preview-body img", []))),
        # THE ELEMENT IS THE PICTURE, NOT THE BOX. With `object-fit`
        # and a full-size element the empty space BESIDE the photograph
        # was inside the image — so a click there landed on the
        # photograph and nothing happened, while a click above or below
        # it closed. Two strips that look identical, behaving
        # differently.
        ("and the element is the picture itself, so what is beside it is not",
         any("width: auto" in b and "height: auto" in b
             for b in rules.get(".win-shot .preview-body img", []))),
        ("which means the box has to centre it",
         any("justify-content: center" in b and "align-items: center" in b
             for b in shot_body)),
        ("a click anywhere that is not the picture closes it",
         'closest("img, .win-bar, a, button")' in desk_js),
        ("but the band keeps its clicks — it is the handle and the name",
         '.win-bar' in desk_js),
    ]


def case_a_picture_fits_the_screen(d: pathlib.Path) -> list[tuple[str, bool]]:
    """An opened photograph is bounded by the screen, not by itself.

    On a phone a picture opened from a desk ran off the side. The cause
    was two rules agreeing with each other and both being wrong:

      the dialog was a grid with an AUTO track, which grows to its
      content — and the content is a photograph 1800 pixels wide, so
      the track blew out past the screen

      the body inside it was `width: max-content`, so it sized to the
      picture too

    Every percentage inside then resolved against 1800 rather than
    against the phone. The height was bounded in viewport units and was
    fine; the width was bounded against a box the picture had sized
    itself, which is no bound at all.

    So the picture is measured against the VIEWPORT in both directions.
    A rule that measures one axis against the screen and the other
    against its own parent will fit on the machine it was written on
    and nowhere else.
    """
    css = (d / "static" / "css" / "site.css").read_text(encoding="utf-8")
    # WITHOUT THE MEDIA QUERIES, for the bound below. A first version
    # searched the whole file for `.doc-scroll { … max-height }` and
    # found the PHONE rule — so deleting the desktop bound entirely
    # left the expectation passing.
    plain_css = re.sub(r"@media[^{]*\{(?:[^{}]|\{[^{}]*\})*\}", "", css)
    css = re.sub(r"/\*.*?\*/", " ", css, flags=re.S)
    rules = {}
    for sel, body in re.findall(r"([^{}]+)\{([^{}]*)\}", css):
        rules.setdefault(sel.strip(), []).append(body)

    img = " ".join(rules.get(".preview-body img", []))
    body = " ".join(rules.get(".preview-body", []))
    dialog = " ".join(rules.get(".win-preview[open]", []))

    return [
        # MEASURED BY THE BOX, NOT GUESSED FROM THE VIEWPORT. The
        # viewport units were right when nothing else could be trusted
        # to have a size. The box is stretched to the dialog now, so it
        # has one — and `100%` of the room the picture actually has is
        # more honest than `100dvh` minus a padding this rule has to
        # remember.
        ("the picture is bounded by the room it has, both ways",
         "max-width: 100%" in img and "max-height: 100%" in img),
        ("and the box has a size of its own to be that percentage of",
         any("align-self: stretch" in b for b in rules.get(".preview-body", []))),
        ("it never scrolls — one click should show the whole picture",
         any("overflow: hidden" in b for b in rules.get(".preview-body", []))),
        ("nothing sizes the box to the picture it holds",
         "max-content" not in body),
        ("and the track it sits in cannot grow past the screen",
         "minmax(0" in dialog),
        ("the picture is still free to keep its shape",
         "width: auto" in img and "height: auto" in img),
    ]


def case_travail_selectionne_is_a_canvas(d: pathlib.Path) -> list[tuple[str, bool]]:
    """She puts each picture where she wants it, and the page obeys.

    THE FOURTH SHAPE THIS PAGE HAS HAD, and the history is the point
    rather than an aside.

    It began as a FRIDGE: a width, an offset off the centre line, and
    a lean, so the pictures sat like postcards held by magnets. She
    rejected the lean and the offset. Then a free width. Then THREE
    COLUMNS, from her own words — *the three columns setting the
    limits of expression* — with a 1,3,2,1,3 rhythm for anything she
    had not placed.

    Then her own selected-work page was measured, which nobody had
    done: `3840 × 14000`, one image, eight pictures, EIGHT different
    widths, and two of them sharing a vertical band. A column grid
    cannot say that. So the road went and this is a canvas — a left, a
    top and a width per picture, all three in percentages of the PAGE
    WIDTH so the composition scales with the window and keeps its
    proportions.

    See specs/the-canvas.md. The oracle is a BUILD, twice, at two
    widths: the numbers in the front matter mean nothing until the
    page puts a picture there.
    """
    # A CANVAS OF THE CASE'S OWN, carrying the composition this case is
    # about.
    #
    # It read `content/travail-selectionne` and asserted her numbers:
    # eight pictures, 01 at (30, 0, 55), the narrowest being 02, the
    # sides alternating eight times. Every one of those is a fact about
    # CONTENT — and the front matter it read says so itself, in a
    # comment: *THESE ARE A DEMONSTRATION, not her layout*. So the hour
    # Bernardo spent dropping his own photographs in there, which is
    # what the panel is FOR, failed five expectations at once and told
    # nobody anything about the engine.
    #
    # The composition moves here, where it belongs: the case owns the
    # thing it asserts. A case may read a file of hers for its BYTES —
    # a photograph has to come from somewhere — but never for how many
    # there are, what they are called, or where she put them.
    here = d / "content" / "une-toile"
    here.mkdir()
    shot = (ROOT / "kit/photos/01-landscape-1800x1200.jpg").read_bytes()
    FRONT_CANVAS = """+++
title = "une toile"
template = "selection.html"

[extra]
kind = "folder"
# OUT OF THE BANDEAU, like the folder this replaces. With it in, the
# first mention of the name on the home page is the nav link, and the
# icon assertion below reads a window of the page around a link
# instead of around an icon — which is how it failed when this fixture
# was first written.
band = false

# EIGHT PICTURES AT EIGHT WIDTHS, with 04 and 05 sharing a vertical
# band to show that two may — the demonstration that used to live in
# content/travail-selectionne/_index.md and is asserted below.
[extra.shot]
"01.jpg" = {{ left = 30, top = 0, width = 55 }}
"02.jpg" = {{ left = 2, top = 48, width = 28 }}
"03.jpg" = {{ left = 42, top = 72, width = 56 }}
"04.jpg" = {{ left = 8, top = 124, width = 48 }}
"05.jpg" = {{ left = 60, top = 150, width = 36 }}
"06.jpg" = {{ left = 4, top = 186, width = 38 }}
"07.jpg" = {{ left = 50, top = 222, width = 46 }}
"08.jpg" = {{ left = 24, top = 268, width = 42 }}
+++

Une selection, plutot que tout.
"""
    for lang in ("", ".en"):
        (here / "_index{}.md".format(lang)).write_text(
            FRONT_CANVAS.format(), encoding="utf-8")
    for i in range(1, 9):
        (here / "{:02d}.jpg".format(i)).write_bytes(shot)

    # A PICTURE SHE HAS NEVER PLACED. Dropping one and finding it
    # nowhere would read as losing it, so it has to appear — below
    # everything, full width. Nothing in the real tree is unplaced,
    # so without this fixture the path is never executed.
    (here / "09.jpg").write_bytes(shot)
    # AND TWO RESERVED NAMES BESIDE THEM. `wallpaper` is no longer
    # reserved here — a canvas draws no wallpaper, so the name means
    # nothing and a photograph she called that is her work. `icon` IS
    # still ours: it is the folder's face on the desk, and showing it
    # among her photographs would be showing it twice.
    (here / "wallpaper.jpg").write_bytes(shot)
    (here / "icon.jpg").write_bytes(shot)
    # THE ONES THE COMPOSITION DOES NOT NAME, listed once here rather
    # than spelled into four expectations below — `09.jpg` was the only
    # one until `wallpaper.jpg` became her work on a canvas, and three
    # assertions quietly meant "the unplaced one" while saying "09".
    NEVER_PLACED = ("09.jpg", "wallpaper.jpg")

    ok, log = build(d)
    html = page(d, "une-toile/index.html")
    # NOT on the element and not on the attribute next door. This read
    # `<main class="canvas" style=` and broke TWICE for reasons that
    # had nothing to do with heights: once when `data-desk` was added
    # between the two, and once when the canvas became a <div> inside
    # the page's own <main>. Anchor on the one thing meant.
    tall = re.search(r'class="canvas"[^>]*--tall:([\d.]+)', html)
    # EACH PROPERTY BY NAME, not the sequence they happen to be written
    # in. This matched `--x; --y; --w; --o` in that exact order with the
    # quote right after, and broke the moment the phone's three numbers
    # were added to the same attribute — every expectation in the case
    # failed at once, for no reason to do with any of them.
    style = {}
    for m in re.finditer(r'data-shot="([^"]+)"[^>]*?style="([^"]*)"', html, re.S):
        style[m.group(1)] = dict(
            (k, v) for k, v in re.findall(r'--([\w-]+)\s*:\s*([^;"]+)',
                                          m.group(2)))

    def prop(name: str, key: str, fallback=None):
        raw = style.get(name, {}).get(key)
        if raw is None:
            return fallback
        try:
            return float(raw)
        except ValueError:
            return raw.strip()

    # EVERY TEMPLATE, not only this one: `section.assets` is the
    # prefixed sort. A page's `assets` are plain paths, which is why
    # page.html does not need this and is not asked for it.
    loose = []
    for f in sorted((d / "templates").glob("*.html")):
        body = f.read_text(encoding="utf-8")
        loops = body.count("in section.assets")
        strips = body.count('config.default_language')
        if loops > strips:
            loose.append("{}: {} loop(s), {} strip(s)".format(
                f.name, loops, strips))

    # THE SAME, READ OFF THE ENGLISH PAGE. A photograph has no
    # language and the composition is one composition.
    en_html = page(d, "en/une-toile/index.html")
    en_put = {}
    for m in re.finditer(r'data-shot="([^"]+)"[^>]*?style="([^"]*)"', en_html, re.S):
        got = dict(re.findall(r'--([\w-]+)\s*:\s*([^;"]+)', m.group(2)))
        def one(k, cast=float):
            try:
                return cast(got.get(k, ""))
            except ValueError:
                return -1.0
        en_put[m.group(1)] = (one("x"), one("y"), one("w"), one("o", int))

    def side(name: str) -> str:
        """Which edge it hangs from, from the pair of margins.

        Read as a WORD rather than two numbers: `--pml:0` comes back as
        0.0 and `--pmr:auto` as a string, and an expectation comparing
        those to "0" and "auto" fails while the page is perfectly
        right.
        """
        left = str(style.get(name, {}).get("pml", "")).strip()
        right = str(style.get(name, {}).get("pmr", "")).strip()
        if left == "auto" and right == "auto":
            return "centre"
        if left == "auto":
            return "right"
        if right == "auto":
            return "left"
        return "none"

    put = {f: (prop(f, "x", -1.0), prop(f, "y", -1.0),
               prop(f, "w", -1.0), int(prop(f, "o", -1)))
           for f in style}

    # A PICTURE THAT IS NOT THERE AT ALL is what half of these are
    # guarding against, so reading it must come back as a plain NO on
    # the expectation rather than a KeyError with no name on it.
    def at(name: str) -> tuple:
        return put.get(name, (-1.0, -1.0, -1.0, -1))

    # WHAT THE MAIN DESK DRAWS FOR IT — its icon, from the home page.
    desk_html = page(d, "index.html")
    cut = desk_html.find("une-toile")
    home_icon = desk_html[max(0, cut - 700):cut + 700] if cut >= 0 else ""

    # AND THE REAL ONE, ASKED SOMETHING THAT STAYS TRUE. Not her
    # numbers: that whatever she keeps in that folder today is on its
    # canvas, and nothing else is. It holds eight placeholders now and
    # two of Bernardo's photographs this afternoon; both are right.
    real_dir = d / "content" / "travail-selectionne"
    real_html = page(d, "travail-selectionne/index.html")
    real_shots = set(re.findall(r'data-shot="([^"]+)"', real_html))
    real_photos = {f.name for f in sorted(real_dir.iterdir())
                   if f.is_file()
                   and f.suffix.lower().lstrip(".") in filetypes.IMAGE_TYPES
                   and f.stem.lower() not in filetypes.SPOKEN_FOR}

    css = (d / "static" / "css" / "site.css").read_text(encoding="utf-8")
    bare = re.sub(r"/\*.*?\*/", " ", css, flags=re.S)
    phone = "".join(re.findall(r"@media \(max-width: 52rem\)\s*\{(.*?)\n\}",
                               bare, re.S))

    # THE COMPOSITION IS PROPORTIONAL, which is the whole reason top is
    # stored against the width. The page carries no pixel anywhere, so
    # the same HTML serves every window — asserted by there being no
    # length unit in what the template wrote.
    units = re.findall(r'--[xyw]:[\d.]+(p[xt]|r?em|v[wh])', html)

    return [
        ("builds", ok),
        # TEN NOW, NOT NINE: the `wallpaper.jpg` above counts. Only
        # `icon` is ours on a page that holds photographs — see
        # filetypes.SPOKEN_FOR_ON_A_CANVAS and `nothing on the canvas
        # disappears`.
        ("every photograph is on the canvas, and only photographs",
         len(put) == 10 and "icon.jpg" not in put, str(sorted(put))),
        # SHE PUT IT THERE, AND IT IS THERE. The three numbers off the
        # rendered page, not out of the file they were written in.
        ("a picture sits where she put it",
         put.get("01.jpg") == (30.0, 0.0, 55.0, 0)),
        ("another sits somewhere else entirely, at its own width",
         put.get("03.jpg") == (42.0, 72.0, 56.0, 2)),
        # CRITERION 7, the one a column grid could not do.
        ("two pictures may share a vertical band",
         at("04.jpg")[1] < at("05.jpg")[1] < at("04.jpg")[1] + 48 * 2 / 3),
        ("and they do not overlap sideways while they do it",
         at("04.jpg")[0] + at("04.jpg")[2] <= at("05.jpg")[0]),
        # CRITERION 8: as tall as the lowest picture reaches, which with
        # the unplaced one below everything is the unplaced one.
        # THE LOWEST OF THEM ALL, found rather than named. This named
        # `09.jpg`, which stopped being the lowest the moment a second
        # unplaced picture existed — and two of them exist now that
        # `wallpaper.jpg` is her work on a canvas.
        ("the canvas is as tall as its lowest picture",
         bool(tall) and abs(float(tall.group(1))
                            - max(v[1] + v[2] * 2 / 3 for v in put.values())) < 0.5,
         tall.group(1) if tall else "no --tall"),
        # IT IS PAPER, NOT THE DESKTOP'S GROUND. The body class was
        # `selection`, which no stylesheet has a rule for, so it fell
        # through to the default — and the default is the dark ground
        # the desk uses. Her white composition arrived on black with
        # her paragraph in white. Her own selected-work page is white.
        ("the canvas is paper, like every other page",
         'class="project"' in html),
        # AND HER WORDS CLEAR THE BAR. The padding that does that lives
        # on `.proj`; the paragraph was outside it, so it started at
        # the top of the window and ran behind "myBureau".
        ("her words are inside the page, not behind the bandeau",
         html.find('class="proj"') < html.find("proj-intro")
         and html.find("proj-intro") < html.find('class="canvas"')),
        # CRITERION 2, the rendered half. It holds eight photographs
        # now, and the fallback for a thing with no declared face is
        # its first one — so the desk would draw `01.jpg` as the
        # folder's icon. It is a FOLDER on the main desktop and its
        # face is a folder drawing, which is what she asked for when
        # she said a dropped picture must not become the icon.
        # NOT "it must be one of ours": she may drop a folder she drew
        # herself, which lands beside the photographs as `icon.*` and
        # is exactly as right. What must never happen is one of HER
        # PHOTOGRAPHS being taken as the face.
        ("whatever she keeps in travail sélectionné is on its canvas,"
         " and nothing else", real_shots == real_photos,
         "page: {} / folder: {}".format(sorted(real_shots), sorted(real_photos))),
        ("the folder's face is not one of its photographs",
         not re.search(r'une-toile/0\d', home_icon)
         and ("img/icons/" in home_icon
              or "une-toile/icon" in home_icon)),
        # CRITERION 13
        ("a picture she never placed still appears, below the rest",
         all(n in put and at(n)[2] == 45.0 for n in NEVER_PLACED)
         and min(at(n)[1] for n in NEVER_PLACED)
             > max(v[1] for k, v in put.items() if k not in NEVER_PLACED),
         str(put)),
        ("and nothing hangs off the right edge",
         all(v[0] + v[2] <= 100 for v in put.values())),
        # CRITERION 6: proportional, so one page serves every width.
        ("the page states no length anywhere — it is all proportion",
         units == []),
        ("and the box reserves its shape before a picture has loaded",
         "aspect-ratio: 100 / var(--tall" in css),
        # CRITERION 12, REWRITTEN 2026-11-15. It read "every picture
        # the whole width", which was the 2026-11-14 decision: the
        # client saw varying widths on a phone and called them
        # raggedness. What she was shown then was widths alone,
        # jittering, with nothing else moving — the page had no
        # composition for them to belong to. It has one now, and the
        # ask was *the aesthetics, this is the essence — something less
        # rigid, so one can see and keep scrolling*. So three things
        # cross over and the coordinates do not: the side, the width
        # within a band, and the pause.
        ("on a phone it is one column, and nothing is positioned",
         ".canvas .shot" in phone and "position: static" in phone),
        ("it runs in the order she arranged them, not zola's",
         "order: var(--o" in phone),
        ("each picture keeps its own width, side and pause",
         "var(--pw" in phone and "var(--pml" in phone
         and "var(--pgap" in phone),
        # AND THE NUMBERS THEMSELVES, off the rendered page.
        ("not one of them is a sliver",
         all(prop(f, "pw", 0) >= 70 for f in style)),
        ("her narrowest is still the narrowest, her widest the widest",
         prop("02.jpg", "pw") == min(prop(f, "pw") for f in style
                                     if f != "09.jpg")
         and prop("03.jpg", "pw") == 100),
        # SIDES: 02 sits at left 2 (centre 16) and 03 at left 42
        # (centre 70) — opposite halves, so opposite edges.
        ("a picture composed on the left hangs from the left",
         side("02.jpg") == "left"),
        ("and one composed on the right hangs from the right",
         side("03.jpg") == "right"),
        ("the sides alternate, as her composition does",
         [side(f) for f in sorted(style) if f not in NEVER_PLACED]
         == ["right", "left", "right", "left", "right", "left",
             "right", "left"],
         str([(f, side(f)) for f in sorted(style)])),
        # PAUSES: hers vary, so these must vary — and the first has
        # none, because there is nothing above it.
        ("the pauses follow the gaps she left, rather than repeating",
         prop("01.jpg", "pgap") == 0
         and len({prop(f, "pgap") for f in style if f != "01.jpg"}) >= 4),
        # THE COMPOSITION IS ONE, NOT ONE PER LANGUAGE.
        ("the English page is built, and places the same pictures",
         en_put == {f: v for f, v in put.items()}),
        # AND EVERY LOOP OVER `section.assets` STRIPS THE LANGUAGE.
        #
        # THIS IS THE ONE THAT HAD TO BE A SOURCE CHECK. A translated
        # section reports its photographs under /<lang>/, and
        # `/en/travail-selectionne/01.jpg` is not a file anybody can
        # measure — `get_image_metadata` stops the build on it. The
        # neighbour scan was added without the strip, and the suite
        # reported eight to thirteen UNRELATED cases failing,
        # differently on every run, none of them naming the cause.
        #
        # Differently on every run because ZOLA IS NOT DETERMINISTIC
        # HERE: the same tree, built six times, failed twice. So no
        # expectation that waits for a build can be trusted to catch
        # it — the build above passes two times in three with the bug
        # in place. The rule itself is what gets asserted instead, and
        # it is exact: a loop over a section's assets that does not
        # strip the prefix is the bug, every time.
        ("every loop over a section's assets strips the language first",
         loose == []),
        ("and a picture she never placed takes none of it",
         prop("09.jpg", "pw") == 100 and side("09.jpg") == "none"),
        ("which is a real order: the lowest picture is read last",
         max(put.items(), key=lambda kv: kv[1][1])[1][3]
         == max(v[3] for v in put.values())),
    ]


def case_the_phone_agrees_with_the_desk(d: pathlib.Path) -> list[tuple[str, bool]]:
    """What she arranges on a desk is the order a phone shows.

    A phone has no room for a surface, so the desk becomes a grid. It
    used to be the filesystem's order — folders first, then files,
    alphabetically — which on DA put the thing she placed at the BOTTOM
    first and the thing she placed at the TOP fifth. She arranged a
    desk and the phone ignored her.

    `order` fixes it with nothing new to learn: y first and x second, so
    the grid reads the way the desk reads, down and then across. On a
    wide screen the property does nothing at all, because the icons are
    placed by --x/--y and are not grid items.
    """
    # A DESK OF OURS, ARRANGED BY US. This read her DA and named
    # `da-theodora-01` as the thing at the top and `da-maison-cosette`
    # as the folder at the bottom — so the case about the phone's
    # reading order rested on two of her projects existing, and on her
    # not moving them.
    a_bureau(d)
    a_project(d, "un-bureau", "en-haut", extra="x = 20\ny = 5\n")
    a_project(d, "un-bureau", "au-milieu", extra="x = 55\ny = 40\n")
    a_folder(d, "un-bureau", "en-bas", children=1,
             extra="x = 30\ny = 80\n")
    ok, log = build(d)
    desk = page(d, "un-bureau/index.html")
    main = re.search(r'<main class="desk".*?</main>', desk, re.S)
    seen = []
    for a in re.findall(r'<a class="icon"[^>]*>', main.group(0) if main else ""):
        vt = re.search(r'data-vt="([^"]+)"', a)
        o = re.search(r"order:(-?[0-9]+)(;| )", a)
        y = re.search(r"--y:([0-9.]+)%", a)
        if vt and o and y:
            seen.append((int(o.group(1)), float(y.group(1)), vt.group(1)))

    by_order = [n for _, _, n in sorted(seen)]
    by_place = [n for _, _, n in sorted(seen, key=lambda r: r[1])]
    # EVERY ICON, not six icons. This said `len(seen) == 6`, which is
    # how many things she keeps on DA — so adding a project to her own
    # bureau failed a case about the phone's reading order. Counting
    # the icons found against the icons that carry all three
    # attributes says the same thing and keeps saying it: it is also
    # the stronger reading, because one icon missing its `order` fails
    # whatever the total is.
    icons = re.findall(r'<a class="icon"[^>]*>', main.group(0) if main else "")

    return [
        ("builds", ok),
        ("there are icons on that desk at all, so this is not vacuous",
         len(icons) >= 3, "{} icons".format(len(icons))),
        ("every icon carries an order", len(seen) == len(icons),
         "{} of {} carry one".format(len(seen), len(icons))),
        ("the order is a whole number, which is all CSS accepts",
         all(isinstance(o, int) for o, _, _ in seen)),
        ("reading the phone's order gives her arrangement, top to bottom",
         by_order == by_place),
        ("the thing she put at the top comes first, not fifth",
         by_order and by_order[0] == "un-bureau-en-haut", str(by_order)),
        ("and the folder she put at the bottom is last, not first",
         by_order and by_order[-1] == "un-bureau-en-bas", str(by_order)),
    ]


def case_a_phone_desk_is_not_a_file_list(d: pathlib.Path) -> list[tuple[str, bool]]:
    """The grid is softened, and NOTHING LEANS.

    Evenly spaced icons in rows with labels underneath is a file
    manager. A desk is not tidy. The icons are smaller and every other
    one sits lower.

    THE LEAN IS GONE, 2026-11-14. The pictures tilted about a degree
    here, and that is the postcard-on-a-fridge effect the client has
    now rejected three times — on `travail sélectionné`, on its phone
    version, and here. A phone was the last place it survived, which is
    why it took three.

    This case used to assert the lean AND that it was applied to the
    <img> rather than to the icon box, because arrange() measures each
    icon with getBoundingClientRect and the measured box of a rotated
    element is its bounding box — bigger than the element, and wrong.
    That second half still matters for anything that ever rotates on a
    desk, so it is kept and widened: nothing in a measured box may
    rotate, and now nothing rotates at all.
    """
    css = (d / "static" / "css" / "site.css").read_text(encoding="utf-8")
    # WITHOUT THE MEDIA QUERIES, for the bound below. A first version
    # searched the whole file for `.doc-scroll { … max-height }` and
    # found the PHONE rule — so deleting the desktop bound entirely
    # left the expectation passing.
    plain_css = re.sub(r"@media[^{]*\{(?:[^{}]|\{[^{}]*\})*\}", "", css)
    css = re.sub(r"/\*.*?\*/", " ", css, flags=re.S)
    rules = {}
    for sel, body in re.findall(r"([^{}]+)\{([^{}]*)\}", css):
        rules.setdefault(sel.strip(), []).append(body)

    # the page assertions below need a built site, not only a stylesheet
    ok, log = build(d)

    # EVERY DESK THE BUILD PRODUCED, found rather than listed. A list of
    # three page paths is a list that goes stale the moment she makes a
    # bureau — and makes a case about how pictures are drawn depend on
    # which bureaus exist.
    untreated, photos_on_desks = [], 0
    for html_file in sorted((d / "public").rglob("index.html")):
        body = html_file.read_text(encoding="utf-8", errors="replace")
        main = re.search(r'<main class="desk".*?</main>', body, re.S)
        if not main:
            continue
        for tag in re.findall(r"<img[^>]*>", main.group(0)):
            # ours are the drawn symbols under img/icons/; everything
            # else on a desk is a file of hers
            if "img/icons/" in tag:
                continue
            if 'class="is-photo"' in tag or 'class="is-drawn"' in tag:
                photos_on_desks += 1
            else:
                untreated.append(
                    "{}: {}".format(html_file.relative_to(d / "public"), tag[:90]))

    leaning = {s: b for s, b in rules.items()
               if ".desk .icon" in s and any("rotate" in x for x in b)}
    on_the_box = [s for s in leaning if not s.rstrip().endswith("img")]
    staggered = [s for s, b in rules.items()
                 if ".desk .icon" in s and any("margin-top" in x for x in b)]
    narrow = [b for b in rules.get(".desk", []) if "grid-template-columns" in b]
    # THE LIFT, AS `:root` DECLARES IT. `.icon:has(img.is-photo)` has to
    # restate it in order to compose a second shadow onto it — a filter
    # list cannot be appended to — so the one thing that can rot here
    # is the two drifting apart. Whitespace normalised: the rule is
    # written over two lines and `:root` over one.
    m = re.search(r"--icon-lift:\s*([^;]+);", css)
    base_lift = " ".join(m.group(1).split()) if m else ""
    photo_lift = " ".join(
        " ".join(rules.get(".icon:has(img.is-photo)", [])).split())

    return [
        ("builds", ok),
        # REVERSED. It asserted that the pictures lean; the client has
        # asked three times for them not to.
        ("nothing on a desk leans", leaning == {}),
        # KEPT AND WIDENED. If anything is ever rotated here again, it
        # must be the <img> and never the icon box — arrange() measures
        # that box, and a rotated box measures bigger than it is.
        ("and if anything ever does, it is the picture, not the measured box",
         on_the_box == []),
        ("every other icon sits lower, so they are not in rows",
         staggered != []),
        ("the icons are smaller than a column of the old grid",
         any("minmax(5.2rem" in b for b in narrow)),
        # A PHOTOGRAPH ON A DESK IS THE WORK, NOT A PRINT OF IT. The
        # white ground and the padding around it made every picture
        # wear a little mount.
        ("a photograph on a desk wears no white mount",
         not any("background: #fff" in b or "padding: 3px" in b
                 for b in rules.get(".icon img.is-photo", []))),
        # but it still has to be told apart from the wallpaper, which
        # is itself one of her photographs
        ("and is still separated from the wallpaper under it",
         photo_lift.count("drop-shadow") == 2, photo_lift),
        # A BOX SHADOW IS A BOX, and her photographs are cut-outs: every
        # image she has committed answers yes to `sips -g hasAlpha`, so
        # her portrait on `about me.txt` wore a grey rectangle around
        # nothing. #187 took this off the drawings and left it here.
        ("by a shadow that follows her alpha, not a rectangle around it",
         not any("box-shadow" in b
                 for b in rules.get(".icon img.is-photo", []))),
        ("and the lift it composes onto is the one :root declares",
         base_lift != "" and base_lift in photo_lift, photo_lift),
        # EVERY image she drops onto ANY desk, not just the one the
        # rule was written for. A first photograph, a cover she put on
        # a project, her portrait on about me.txt — all her work, all
        # treated the same. Only a drawn `.svg` is one of our symbols.
        # EVERY PICTURE ON EVERY DESK, rather than one, five and three.
        # Those were how many photographs her desks happened to hold,
        # so throwing one project away failed a case about how a
        # photograph is drawn — and when she deletes the demo projects,
        # which is the first thing she will do, all three numbers go.
        #
        # The rule itself is not about how many: anything on a desk
        # that is NOT one of our drawn symbols is her work and is
        # treated as such. Written that way it also catches the thing
        # the count could not — a new desk, or a new kind of picture,
        # arriving untreated.
        ("every picture on every desk is either her work or a symbol"
         " of ours", untreated == [], "; ".join(untreated[:2])),
        ("and there are photographs on them to find, so this is not"
         " vacuous", photos_on_desks >= 2,
         "{} found".format(photos_on_desks)),
        ("her portrait among them, at its own shape and not a square",
         bool(re.search(r'data-vt="about-me-txt"[^>]*>\s*<img class="is-photo"'
                        r'[^>]*about\.[^>]*width="(?!160")',
                        page(d, "index.html"), re.S))),
        # and the symbols are still symbols: the home desk has more
        # icons than photographs on it, which is only true while the
        # drawn ones are left alone
        ("a drawn symbol is still a symbol",
         len(re.findall(r'<a class="icon"',
                        re.search(r'<main class="desk".*?</main>',
                                  page(d, "index.html"), re.S).group(0)))
         > len(re.findall(r'<img class="is-photo"',
                          re.search(r'<main class="desk".*?</main>',
                                    page(d, "index.html"), re.S).group(0)))),
    ]


def case_a_phone_desk_can_grow(d: pathlib.Path) -> list[tuple[str, bool]]:
    """With no JavaScript, a phone desk must not hide its own icons.

    The script is what turns the grid into objects you can pick up.
    Without it the grid is all there is — and a grid of fifteen icons
    inside a box pinned to one screen, with no `overflow`, simply ends.
    The icons below the fold are built, laid out, and unreachable, with
    nothing on screen saying so.

    `min-height` is the whole fix: the desk is still one screen when
    one screen is enough, and grows when it is not. The brief asks for
    a page "de la taille d'un écran qui ne s'étend pas" and that still
    holds on a laptop, which is where it was asked for.

    The desk-check covers the half this cannot see — that the script
    pins the grown height before making the icons absolute.
    """
    css = (d / "static" / "css" / "site.css").read_text(encoding="utf-8")
    # WITHOUT THE MEDIA QUERIES, for the bound below. A first version
    # searched the whole file for `.doc-scroll { … max-height }` and
    # found the PHONE rule — so deleting the desktop bound entirely
    # left the expectation passing.
    plain_css = re.sub(r"@media[^{]*\{(?:[^{}]|\{[^{}]*\})*\}", "", css)
    css = re.sub(r"/\*.*?\*/", " ", css, flags=re.S)
    rules = {}
    for sel, body in re.findall(r"([^{}]+)\{([^{}]*)\}", css):
        rules.setdefault(sel.strip(), []).append(body)

    # the narrow .desk is the one inside the 40rem band; a brace-naive
    # parse reaches it because @media bodies are never innermost
    narrow = [b for b in rules.get(".desk", []) if "grid-template-columns" in b]
    wide = [b for b in rules.get(".desk", []) if "grid-template-columns" not in b]

    def pins_height(bodies: list) -> bool:
        return any(re.search(r"(^|[;\s])height\s*:", b) for b in bodies)

    return [
        ("the narrow desk rule was found at all", narrow != []),
        ("a phone desk may grow past one screen",
         any("min-height" in b for b in narrow)),
        ("and it does not pin a height, which is what hid the icons",
         not pins_height(narrow)),
        ("a wide desk is still exactly one screen, as the brief asks",
         wide != [] and pins_height(wide)),
        ("a phone's first row clears the bandeau by its MEASURED height,"
         " not by a number somebody guessed",
         any("var(--bar-h" in b for b in narrow)),
        ("and there is still an answer for a visitor with no script",
         any(re.search(r"var\(--bar-h,\s*[0-9.]+rem\)", b) for b in narrow)),
        ("the grid adapts across the band rather than always being three",
         any("auto-fill" in b for b in narrow)),
    ]


def case_one_set_of_breakpoints(d: pathlib.Path) -> list[tuple[str, bool]]:
    """Every breakpoint in the stylesheet is one of the four named ones.

    CSS has no variables in a media query, so the numbers are typed out
    wherever they are used — which is how four of them became four
    accidents, none named, each an independent decision. One of them
    sat at 46rem for no reason anybody had written down.

    This does not stop a fifth band. It stops a fifth being added
    WITHOUT SAYING WHAT IT MEANS: the header at the top of site.css is
    the list, and a number missing from it fails here until somebody
    writes the line explaining it.

    Only width and height bands are counted. `prefers-reduced-motion`,
    `prefers-reduced-transparency` and `hover` are not screen sizes and
    are nobody's accident.
    """
    css = (d / "static" / "css" / "site.css").read_text(encoding="utf-8")
    # WITHOUT THE MEDIA QUERIES, for the bound below. A first version
    # searched the whole file for `.doc-scroll { … max-height }` and
    # found the PHONE rule — so deleting the desktop bound entirely
    # left the expectation passing.
    plain_css = re.sub(r"@media[^{]*\{(?:[^{}]|\{[^{}]*\})*\}", "", css)
    named = {"56rem", "52rem", "40rem"}
    tall = {"30rem"}

    widths = set(re.findall(r"@media\s*\(\s*max-width:\s*([0-9.]+rem)\s*\)", css))
    heights = set(re.findall(r"@media\s*\(\s*max-height:\s*([0-9.]+rem)\s*\)", css))
    # a band is only named if the header actually explains it
    header = css[:css.index("last resort on narrow laptops")] if \
        "last resort on narrow laptops" in css else ""
    explained = {b for b in named | tall if b.replace("rem", "") in header}

    # pixels are the other way to smuggle one in
    pixels = re.findall(r"@media[^{]*\b(?:max|min)-(?:width|height):\s*[0-9.]+px", css)

    # AND THE ONE THE SCRIPT HOLDS. `desk.ts` asks
    # `matchMedia("(max-width: 40rem)")` to know whether the desk is a
    # grid, which is a FOURTH copy of a number the stylesheet also
    # keeps — and nothing compared them. They agree today; move the
    # CSS band and the two disagree inside a window a couple of rem
    # wide, where the script pins widths for a grid that is not there.
    # That is the "the icons fill the screen" failure the code comments
    # already describe. Audit 6.
    in_script = set(re.findall(r'max-width:\s*([0-9.]+rem)',
                               (d / "src" / "desk.ts").read_text(encoding="utf-8")))

    return [
        ("every width band is one of the named ones", widths <= named),
        ("and every height band is too", heights <= tall),
        ("the band the script asks about is one the stylesheet has",
         in_script <= widths),
        ("and it is the one that makes the desk a grid",
         "40rem" in in_script
         and bool(re.search(r"@media\s*\(\s*max-width:\s*40rem\s*\)[^{]*\{"
                            r"(?:[^{}]|\{[^{}]*\})*?\.desk\s*\{[^}]*grid", css))),
        ("each one is explained where they are listed",
         explained == named | tall),
        ("nothing smuggles a band in as pixels", pixels == []),
        ("the stray at 46rem is gone", "46rem" not in widths),
    ]


def case_a_gif_she_made_loops(d: pathlib.Path) -> list[tuple[str, bool]]:
    """tools/gif.py writes a GIF that actually repeats.

    The loop is the whole feature. A GIF written without the
    NETSCAPE2.0 block plays once and stops, which on a desk looks like
    a still that twitched as the page loaded — and converters hand that
    back without mentioning it. kit/wrong/plays-once.gif is that file,
    kept on purpose.

    ffmpeg is what reads the photographs, and it is not on her machine
    by default. Where it is absent this says so and checks nothing,
    rather than passing quietly and reporting a tool that was never
    run.
    """
    if not gif.have_ffmpeg():
        return [("ffmpeg is not on this machine, so the gif maker was"
                 " NOT checked — everything else here was", True)]

    # TWO DIFFERENT SHAPES, WHICH IS THE WHOLE POINT NOW.
    #
    # This read two of her photographs out of the sandbox, and they
    # happened to be the same shape — so the case passed for a year
    # while `gif.make` could not do the normal thing. Photographs are
    # rarely all one shape; when Bernardo's own tree finally held two
    # that were not, the answer was an ffmpeg memory address:
    #
    #     Error while filtering: Internal bug, should not have happened
    #
    # A landscape and an upright, from the kit, so the frames are ours
    # and the mismatch is deliberate rather than lucky.
    frames = [ROOT / "kit/photos/01-landscape-1800x1200.jpg",
              ROOT / "kit/photos/02-portrait-1200x1800.jpg"]
    out = d / "made.gif"
    gif.make(out, frames, width=120)
    # AND A DOSSIER'S PAGES, which are all one shape — the case the
    # crop must leave alone.
    same = d / "same.gif"
    gif.make(same, [ROOT / "kit/photos/01-landscape-1800x1200.jpg",
                    ROOT / "kit/photos/07-busy-1600x1000.jpg"], width=120)
    # The first frame gives the shape: 1800x1200 at 120 wide is 80 tall.
    made_shape = _gif_shape(out)
    # THE SAME TWO, THE OTHER WAY ROUND. Asserting (120, 80) twice
    # proves one thing twice; reversing the order is what proves the
    # FIRST frame is the one that decides. 1200x1800 at 120 wide is
    # 180 tall, so the answer has to flip.
    upright = d / "upright.gif"
    gif.make(upright, list(reversed(frames)), width=120)

    refused_one = refused_missing = False
    try:
        gif.make(d / "nope.gif", [frames[0]], width=120)
    except gif.Refused:
        refused_one = True
    try:
        gif.make(d / "nope.gif", [frames[0], d / "not-here.jpg"], width=120)
    except gif.Refused:
        refused_missing = True

    # A PROJECT OF OURS WEARING ONE, so the desk half of this case does
    # not rest on the demo content still being there.
    wears = a_project(d, "un-bureau", "qui-bouge")
    (wears / "icon.gif").write_bytes(
        (ROOT / "kit" / "icons" / "icon-loop.gif").read_bytes())
    ok, log = build(d)
    desk = page(d, "un-bureau/index.html")
    m = re.search(r'<a class="icon"[^>]*qui-bouge[^>]*>.*?<img[^>]*src="([^"]+)"',
                  desk, re.S)
    src = m.group(1) if m else ""
    return [
        ("it writes a gif at all", out.is_file() and out.stat().st_size > 0),
        ("and that gif carries the block that makes it repeat", gif.loops(out)),
        # THE BUG, NAMED. Two photographs of different shapes is what
        # anybody would pick, and it answered with an internal ffmpeg
        # error until the frames were given one box first.
        ("a landscape and an upright make a gif, not an ffmpeg bug",
         made_shape == (120, 80), str(made_shape)),
        ("the first picture gives the shape, so she can predict it",
         _gif_shape(upright) == (120, 180), str(_gif_shape(upright))),
        ("and pages that are already one shape come out the same way",
         gif.loops(same) and _gif_shape(same) == (120, 80),
         str(_gif_shape(same))),
        ("one picture is refused — one picture does not move",
         refused_one),
        ("and so is a frame that is not there, rather than half a gif",
         refused_missing),
        # ONE OF OURS WEARS ONE. This asserted that the DEMO project
        # `douze-regards` carries an `icon.gif` — which is true of the
        # placeholder content and stops being true the day she clears
        # it out. What the case is about is that a GIF named as an icon
        # reaches the desk as a GIF, so the fixture wears it.
        ("a project wearing a gif shows it on the desk, unresized",
         src.endswith("/icon.gif"), src),
        ("and the site still builds with it in", ok),
        ("the one kept on the wrong shelf really does not loop",
         not gif.loops(ROOT / "kit" / "wrong" / "plays-once.gif")),
    ]


def case_a_gif_among_her_photographs_moves(
        d: pathlib.Path) -> list[tuple[str, bool]]:
    """A GIF she puts among a project's photographs keeps moving.

    THE SIBLING OF `an animated icon survives`, which predicted this
    exact bug and guarded only the icon: "the day anyone routes icons
    through the resizer for consistency, every animation on the site
    becomes a still frame and nothing says so". It was the other way
    round — the icon was careful and the four photograph paths were
    not. `selection.html` had the rule and said so in a comment;
    `page.html`, `gallery.html` and `_preview.html` sent every GIF
    through `resize_image`, which hands back frame one.

    Reported by her on 2026-12-19, against a GIF on a project page:
    the panel took the file and answered "un GIF", and the page showed
    a still of it. The panel was telling the truth.

    WHAT IS ASSERTED is that the file is referenced directly and
    nothing resized stands in for it, in every path that draws one of
    her photographs. Whether it ANIMATES is the browser's business and
    no check here can see it — the same honest limit the icon case
    states.
    """
    proj = a_project(d, name="un-projet", photographs=1)
    (proj / "02.gif").write_bytes(TINY_GIF)
    gal = a_gallery(d, 2)
    (gal / "03.gif").write_bytes(TINY_GIF)
    # ONE PHOTOGRAPH, OR IT IS NOT A PREVIEW — _icon.html sends a folder
    # of several to its page instead, so the project above has no
    # preview dialog at all and the moving one needs a folder of its
    # own. Found by this case failing, which is the point of it.
    seule = a_project(d, name="un-projet-qui-bouge", photographs=0)
    (seule / "01.gif").write_bytes(TINY_GIF)
    ok, log = build(d)

    on_the_page = page(d, "un-bureau/un-projet/index.html")
    desk = page(d, "un-bureau/index.html")
    grid = page(d, "une-galerie/index.html")

    def tags(html: str, needle: str) -> list:
        """Every <img> tag mentioning a file, src and srcset together."""
        return [t for t in re.findall(r"<img[^>]*>", html) if needle in t]

    def whole(html: str, needle: str) -> bool:
        """Served as itself: at least one tag, every one of them naming
        the file directly, none of them resized, and no second
        candidate offered — there is one file and it is the whole of
        it."""
        found = tags(html, needle)
        return bool(found) and all(
            'src="' in t and needle in t and "webp" not in t
            and "processed_images" not in t and "srcset" not in t
            for t in found)

    # THE TWO REGIONS of the desk that draw the moving project: the
    # dialog the click opens, and the icon that opens it.
    def region(pattern: str) -> str:
        m = re.search(pattern, desk, re.S)
        return m.group(0) if m else ""

    dialog = region(r'<dialog class="win win-preview"[^>]*qui-bouge.*?</dialog>')
    face = region(r'<a class="icon"[^>]*qui-bouge.*?</a>')

    kept = d / "public" / "un-bureau" / "un-projet" / "02.gif"

    return [
        ("builds", ok, log[-400:]),
        # THE PATH SHE REPORTED.
        ("a gif among a project's photographs is served whole",
         whole(on_the_page, "02.gif"), str(tags(on_the_page, "02.gif"))),
        # AND THE OTHER THREE, because a rule that holds in one of four
        # places is how this got here.
        ("a gif in a gallery moves in the grid and in the viewer",
         whole(grid, "03.gif") and len(tags(grid, "03.gif")) == 2,
         str(tags(grid, "03.gif"))),
        # TWO PICTURES OF THE SAME FILE SIT ON THAT DESK — the icon and
        # the preview behind it — so each half is asked about its own
        # region of the page. Read whole, a mutation in the preview
        # failed the expectation NAMED FOR THE ICON, which is the kind
        # of signal that sends the next reader to the wrong template.
        ("a gif in the preview a desk opens moves too",
         whole(dialog, "01.gif"), str(tags(dialog, "01.gif"))),
        # THE FIFTH PATH, and this case is the only reason it was found:
        # a project whose only photograph is a GIF is also wearing it as
        # its FACE, through _icon.html's first-photograph fallback,
        # which resized unconditionally. The desk showed a still and the
        # preview behind it moved.
        ("and a project wearing one as its face moves on the desk",
         whole(face, "01.gif"), str(tags(face, "01.gif"))),
        # AND THE THING THAT MUST NOT CHANGE: everything that is not a
        # GIF still goes through the resizer. Serving her photographs
        # whole would be a far worse bug than the one being fixed.
        #
        # ASKED WITHOUT A FILE NAME, because a resized picture does not
        # carry one: `resize_image` hands back a hash under
        # processed_images. So the question is the one that matters
        # anyway — is any .jpg on this page being served as itself? The
        # first version looked for "01.jpg" in an <img> tag and found
        # nothing to judge, which passes as emptiness rather than
        # failing as a fact.
        ("the photograph beside it is still resized",
         "webp" in on_the_page
         and not re.search(r'src="[^"]*\.jpg"', on_the_page),
         on_the_page[:0]),
        ("and so are the gallery's",
         "webp" in grid and not re.search(r'src="[^"]*\.jpg"', grid)),
        # IT REACHES THE SITE AT ALL, and unaltered.
        ("the gif arrives byte for byte", kept.exists()
         and kept.read_bytes() == TINY_GIF),
        # look.py is the other half of the decision: a GIF is served
        # whole, so its weight is hers, and something has to say when
        # it is heavy. It used to say so only for a canvas and a
        # gallery, because those were the only two that served one
        # whole.
        ("look.py weighs a gif on a project page, not only in a gallery",
         'template = "(selection|gallery)' not in
         (ROOT / "tools" / "look.py").read_text(encoding="utf-8")),
    ]


def case_an_animated_icon_survives(d: pathlib.Path) -> list[tuple[str, bool]]:
    """A GIF dropped in as the icon reaches the desk untouched.

    A dense piece of work — a twenty-page dossier — has nothing to show
    on a desk but a document icon. So she drops `icon.gif` beside it:
    a few of its pages looping, and the click still opens the document.

    This works today only because an icon SHE names is served through
    `get_url`, while the first-photograph fallback goes through
    `resize_image`. The day anyone routes icons through the resizer for
    consistency, every animation on the site becomes a still frame and
    nothing says so — the page builds, the icon appears, and only she
    notices it stopped moving.

    What is asserted is that the file survives: referenced directly and
    copied byte for byte. Whether it ANIMATES is the browser's business
    and no check here can see it.
    """
    p = d / "content" / "un-autre-bureau" / "dossier"
    p.mkdir()
    (p / "index.md").write_text(FRONT.format(title="dossier.pdf", extra=""),
                                encoding="utf-8")
    (p / "brochure.pdf").write_bytes(TINY_PDF)
    (p / "icon.gif").write_bytes(TINY_GIF)
    # a photograph too, which the icon must WIN over — otherwise the
    # resized still would be chosen and this would pass by accident
    shutil.copyfile(ROOT / "kit/photos/01-landscape-1800x1200.jpg", p / "01.jpg")
    ok, log = build(d)
    desk = page(d, "un-autre-bureau/index.html")
    m = re.search(r'<a class="icon"[^>]*dossier[^>]*>.*?<img[^>]*src="([^"]+)"',
                  desk, re.S)
    src = m.group(1) if m else ""
    out = d / "public" / "un-autre-bureau" / "dossier" / "icon.gif"
    return [
        ("builds", ok),
        ("the desk points straight at the gif she dropped in",
         src.endswith("/icon.gif")),
        ("it did NOT go through the resizer, which would flatten it",
         "processed_images" not in src),
        ("and the file arrives byte for byte, loop block and all",
         out.is_file() and out.read_bytes() == TINY_GIF),
        ("her icon beats the photograph beside it",
         ".jpg" not in src and ".webp" not in src),
        ("and the click still opens the document, not the gif",
         'href="https://bdcbqa314159.github.io/myBureau/un-autre-bureau/dossier/"'
         in desk),
    ]


def case_every_write_goes_through_the_gate(d: pathlib.Path) -> list[tuple[str, bool]]:
    """verbs.atomic() is the last gate, and nothing may step around it.

    It writes through a temp file and renames, because `zola serve` is
    watching and a plain write is visible half-finished. It also
    refuses a content .md that would have no front matter — which is
    the gate standing in for a corruption whose cause was never found.

    Its docstring said every write came through it. Three did not:
    `new_project`, `new_bureau` and the journal rewrite inside `undo`.
    A false promise about a safety gate is worse than a missing gate,
    because it is the sentence the next person reads instead of
    checking. This asserts the sentence.

    The one exception is appending a single line to the journal, which
    is append-only by design and named here so it cannot be mistaken
    for a fourth bypass.
    """
    src = (ROOT / "tools" / "studio" / "verbs.py").read_text(encoding="utf-8")
    direct = []
    for n, line in enumerate(src.splitlines(), 1):
        if ".write_text(" in line or ".write_bytes(" in line:
            # the gate's own temp file is how it does its job
            if "tmp.write_text" in line or "tmp.write_bytes" in line:
                continue
            direct.append("{}: {}".format(n, line.strip()[:60]))
    return [
        ("nothing in verbs.py writes to disk around the gate", direct == []),
        ("the gate still refuses a file with no front matter",
         "_no_front_matter" in src and "raise Refused" in src),
        ("and still writes through a temp file it renames into place",
         "os.replace(tmp, p)" in src),
        ("the journal's one append is the only exception, and it is named",
         'JOURNAL.open("a"' in src),
    ]


def case_the_band_says_what_she_asked_for(d: pathlib.Path) -> list[tuple[str, bool]]:
    """The bandeau holds her brief's words, and nothing it collected.

    Her brief names four: *"DA / Graphic Design / pellicules /
    contact"*. The band was built from every first-class folder, so
    `travail sélectionné` arrived in it by existing — it comes from her
    own portfolio, where it is a page rather than a heading.

    `band = false` keeps a folder out of it. **Out of the band is not
    out of the site**: it is still on the desk, still has its page,
    still reachable — which is what the second half of this asserts,
    because "removed from the band" would otherwise be satisfied by
    deleting the folder.

    The language link is the fifth word and is now the same word as the
    others: it was uppercased, shrunk and faded, three ways of saying
    "this one is different" in a band whose other words are none of
    those things.
    """
    ok, log = build(d)
    home = page(d, "index.html")
    nav = re.search(r'<nav class="bar-nav">.*?</nav>', home, re.S)
    words = [w.strip() for w in re.findall(r"<a[^>]*>([^<]*)</a>",
                                           nav.group(0) if nav else "")]
    css = re.sub(r"/\*.*?\*/", " ",
                 (d / "static" / "css" / "site.css").read_text(encoding="utf-8"),
                 flags=re.S)
    rules = {}
    for sel, body in re.findall(r"([^{}]+)\{([^{}]*)\}", css):
        rules.setdefault(sel.strip(), []).append(body)
    lang = " ".join(rules.get(".bar-lang", []))
    desk = re.search(r'<main class="desk".*?</main>', home, re.S)

    return [
        ("builds", ok),
        # HER BRIEF'S FOUR WORDS, while the demonstration is the site.
        # See still_the_demonstration: on a fork carrying somebody
        # else's work this is a red check about a folder they renamed on
        # purpose, and a red check costs them the deploy.
        # HER BRIEF'S FOUR WORDS, while the demonstration is the site.
        # On a fork carrying somebody else's work this is a red check
        # about folders they renamed on purpose — and a red check costs
        # them the deploy. See still_the_demonstration.
        ("the band is her four words, and the language"
         if still_the_demonstration() else
         "the content is no longer the demonstration, so the four words"
         " were NOT checked — everything else here was",
         words == ["DA", "graphic design", "pellicules", "contact", "en"]
         if still_the_demonstration() else True, str(words)),
        ("travail sélectionné is not among them",
         not any("travail" in w for w in words)),
        # out of the band, not out of the site
        ("but it is still on the desk",
         bool(desk) and "travail-selectionne" in desk.group(0)),
        ("and its page is still built",
         'class="canvas"' in page(d, "travail-selectionne/index.html")),
        ("the language link is not shouted, shrunk or faded",
         "uppercase" not in lang and "font-size" not in lang
         and "opacity" not in lang),
        # THE SAME GUARD, for the same reason: these two words are the
        # demonstration's. What is being checked here is that the
        # language link did not eat the band, so on any other content
        # the honest version is "the band still has words in it".
        ("and the band's own words are untouched by that"
         if still_the_demonstration() else
         "and the band still has words of its own beside the language",
         ("graphic design" in words and "contact" in words)
         if still_the_demonstration()
         else len([w for w in words if w not in ("en", "fr")]) > 0,
         str(words)),
    ]


def case_the_form_can_be_filled_on_a_phone(d: pathlib.Path) -> list[tuple[str, bool]]:
    """Tapping a field must not zoom the page.

    iOS enlarges the whole document when a field smaller than 16px
    takes focus, and leaves the visitor to pinch back out. The form
    inherits `--f-2`, which is about 13px on a phone, through
    `font: inherit` — so tapping "mail" zoomed her contact form on
    every iPhone.

    This is the one surface on the site that takes typed input, and the
    one place where a visitor giving up costs her an enquiry rather
    than a second click. The keyboard matters too: `type="email"` is
    what puts the @ on it.
    """
    css = (d / "static" / "css" / "site.css").read_text(encoding="utf-8")
    # WITHOUT THE MEDIA QUERIES, for the bound below. A first version
    # searched the whole file for `.doc-scroll { … max-height }` and
    # found the PHONE rule — so deleting the desktop bound entirely
    # left the expectation passing.
    plain_css = re.sub(r"@media[^{]*\{(?:[^{}]|\{[^{}]*\})*\}", "", css)
    css = re.sub(r"/\*.*?\*/", " ", css, flags=re.S)
    rules = {}
    for sel, body in re.findall(r"([^{}]+)\{([^{}]*)\}", css):
        rules.setdefault(sel.strip(), []).append(body)
    fields = " ".join(rules.get(".contact-form input, .contact-form textarea", []))
    ok, log = build(d)
    html = page(d, "index.html")
    form = re.search(r"<form[^>]*contact-form.*?</form>", html, re.S)
    inside = form.group(0) if form else ""

    return [
        ("builds", ok),
        ("a field is never smaller than the size that makes iOS zoom",
         "max(16px" in fields),
        ("and it is set after `font: inherit`, which would undo it",
         fields.find("font: inherit") < fields.find("max(16px")),
        ("the address field asks for the keyboard with an @ on it",
         'type="email"' in inside),
        ("and offers the address the phone already knows",
         'autocomplete="email"' in inside),
        ("on a phone the fields are tall enough to hit with a thumb",
         any(".contact-form input" in sel and "padding: .55rem" in " ".join(b)
             for sel, b in rules.items())),
    ]


def _reads_the_config(d: pathlib.Path) -> bool:
    """Change the list in the scratch config; the reader must change."""
    cfg = d / "config.toml"
    was = cfg.read_text(encoding="utf-8")
    try:
        cfg.write_text(re.sub(r'not_photographs = \[[^\]]*\]',
                              'not_photographs = ["vignette"]', was),
                       encoding="utf-8")
        return filetypes.spoken_for(d) == {"vignette"}
    finally:
        cfg.write_text(was, encoding="utf-8")


def case_one_reader_for_the_file_types(d: pathlib.Path) -> list[tuple[str, bool]]:
    """Which files are photographs is answered in one place.

    `config.toml` owns it — the templates read it from there, and it is
    what somebody edits to add a format. It was also written out in
    four more: hardcoded sets in `model.py` and `verbs.py`, and a
    reader each in `look.py` and this file.

    They agreed on the day it was found, which is the whole danger: add
    `heic` to config.toml and the site would render it while the panel
    refused the file, with nothing saying why. The panel is the thing
    she uses.

    tools/filetypes.py is the one reader now. This is what stops a
    sixth copy.

    THE NAMES ARE THE SAME STORY. `icon`, `poster`, `wallpaper`,
    `about` — the files that are ours rather than hers — were a list in
    config.toml with three names, a hardcoded set in model.py with
    four, another in verbs.py with four, and a two-name tuple in
    look.py written out twice.

    look.py's was live rather than theoretical: with `wallpaper`
    missing, a folder holding nothing but a wallpaper counted as a
    folder with work in it, so "no pictures and almost no text — this
    page is empty" could never fire on a converted desk, which is the
    shape that most needs telling.
    """
    owner = ROOT / "tools" / "filetypes.py"
    here = sorted(list((ROOT / "tools").glob("*.py"))
                  + list((ROOT / "tools" / "studio").glob("*.py")))
    # BY THE NAME, NOT BY THE CONTENTS. A first version matched any set
    # holding an extension, which caught `SHOWS_AS_IMAGE` in verbs.py —
    # and that one must stay. It answers a different question: what a
    # browser can decode from SNIFFED BYTES. It holds `svg`, which the
    # site does not list, and omits `jpg`, because the sniffed subtype
    # of a JPEG is "jpeg". Merging it into this would be the DRY rule
    # applied to characters rather than to knowledge.
    #
    # So this names the four that really were copies of one answer.
    pattern = re.compile(r"^\s*(IMAGE|VIDEO|DOC|MEDIA)\s*=\s*\{", re.M)
    copies = [str(f.relative_to(ROOT)) for f in here
              if f != owner and pattern.search(f.read_text(encoding="utf-8"))]
    conf = filetypes.read(d)
    # A COLLECTION HOLDING TWO OF THE NAMES. Not any mention of them:
    # `f.stem.lower() == "poster"` is a module naming the one file it
    # is about to write, which is a different thing and must stay. Two
    # together in one literal is a list, and a list is a copy.
    pair = re.compile(r'[\{\(\[][^\{\}\(\)\[\]]*"(?:icon|poster|wallpaper|about)"'
                      r'[^\{\}\(\)\[\]]*,[^\{\}\(\)\[\]]*'
                      r'"(?:icon|poster|wallpaper|about)"')
    # THIS FILE IS EXEMPT, and only this file: a check has to write the
    # names down to assert them, which is what the expectation below
    # does three lines from here. Everything else that holds two of
    # them in one literal is keeping a list.
    name_copies = [str(f.relative_to(ROOT)) for f in here
                   if f not in (owner, ROOT / "tools" / "content-check.py")
                   and pair.search(_uncommented(f.read_text(encoding="utf-8")))]
    return [
        ("the one reader exists", owner.is_file()),
        ("and nothing else spells that answer out", copies == []),
        ("the byte-sniffing sets are left alone, being a different question",
         "SHOWS_AS_IMAGE" in (ROOT / "tools" / "studio" / "verbs.py").read_text(encoding="utf-8")),
        ("it reads the config it is pointed at, not this repository's",
         conf["image"] == filetypes.read(d)["image"]),
        ("the panel's two modules take their answer from it",
         all("filetypes." in (ROOT / m).read_text(encoding="utf-8")
             for m in ("tools/studio/model.py", "tools/studio/verbs.py"))),
        ("and so does the tool that tells her the site is sound",
         "filetypes." in (ROOT / "tools" / "look.py").read_text(encoding="utf-8")),
        ("the names that are ours live in the config as well",
         "not_photographs" in (d / "config.toml").read_text(encoding="utf-8")),
        ("and the reader hands back every one of them",
         filetypes.spoken_for(d)
         == {"icon", "poster", "wallpaper", "about"}),
        ("nothing in tools/ keeps a second list of them",
         name_copies == []),
        # THE CONTROL. Without it, a reader that returned an empty set
        # would satisfy every expectation above — nothing would hold a
        # second list because there would be no list to hold. So: edit
        # the fixture's config and the answer must follow it.
        ("and it is really read from there, not built into the reader",
         _reads_the_config(d)),
    ]


def case_one_module_knows_what_a_content_file_is(d: pathlib.Path) -> list[tuple[str, bool]]:
    """Nobody splits on the fence by hand any more.

    A content file is `+++`, a header, `+++`, her words. That was
    written out in nine places across four modules, each deciding for
    itself what a malformed file meant. They never disagreed — they
    were nine chances to, and the one bug nobody could explain was a
    header going missing.

    tools/frontmatter.py owns it now. This is what stops the tenth
    copy: a new hand-rolled split is a failing check rather than
    something noticed years later, when two of them have drifted.
    """
    here = sorted(list((ROOT / "tools").glob("*.py"))
                  + list((ROOT / "tools" / "studio").glob("*.py")))
    owner = ROOT / "tools" / "frontmatter.py"
    rolled = []
    for f in here:
        if f == owner:
            continue
        text = f.read_text(encoding="utf-8")
        # the docstring of the owner is allowed to name it; code is not
        if re.search(r'split\(\s*["\']\+\+\+["\']\s*\)', text):
            rolled.append(str(f.relative_to(ROOT)))
    # ---- AUDIT 2: AND NOBODY KEEPS A SECOND COPY OF THE ANSWER ----
    #
    # Three readers had drifted from the writer, each in its own way,
    # and each cost something different. See specs/the-audit.md.
    import importlib.util
    spec = importlib.util.spec_from_file_location("fm_owner", owner)
    fm = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(fm)

    # A2-F3 — look.py asked only "does it start with +++ and hold two".
    # `+++title = "x"` passes that, and it is the file that broke the
    # site twice: the tool whose job is to say what will not work said
    # nothing while zola refused the build.
    broken = '+++title = "x"\n+++\n\nUn texte.\n'
    (a_project(d) / "index.md").write_text(
        broken, encoding="utf-8")
    looked = subprocess.run([sys.executable, "tools/look.py"], cwd=d,
                            capture_output=True, text=True)
    built, _ = build(d)

    # A2-F5 — `body()` returned the text between the second fence and a
    # THIRD, so a paragraph containing `+++` came back cut off. The
    # panel showed the short version and saving wrote it to disk.
    whole = "Avant.\n\n+++ et après +++\n\nAprès."
    page = '+++\ntitle = "x"\n+++\n\n' + whole + "\n"

    # A2-F1 — the escaped file name the panel writes, read back.
    header = ('\ntitle = "p"\n\n[extra.alt]\n'
              '"' + fm.toml_name('vue "x".jpg') + '" = "Une silhouette."\n')

    return [
        ("the module that knows what a content file is exists", owner.is_file()),
        ("and nothing else splits on the fence by hand", rolled == []),
        ("the four that used to are reading from it now",
         all("import frontmatter" in (ROOT / m).read_text(encoding="utf-8")
             for m in ("tools/look.py", "tools/studio/model.py",
                       "tools/studio/verbs.py", "tools/studio/check.py"))),
        # A2-F3
        ("a file zola refuses is refused by look.py too, not cleared",
         looked.returncode == 1 and not built),
        ("  and it says which line is wrong",
         "première ligne" in looked.stdout),
        # A2-F5
        ("her words survive a +++ inside them",
         fm.body(page).strip() == whole.strip()),
        # A2-F1 — one spelling for a name, written and read by one module
        ("a file name with a quote is escaped going in",
         fm.toml_name('vue "x".jpg') == 'vue \\"x\\".jpg'),
        ("  and comes back out whole",
         fm.map_of(header, "extra.alt").get('vue "x".jpg') == "Une silhouette."),
        ("  and an ordinary name still does",
         fm.map_of('\n[extra.place]\n"01.jpg" = 3\n', "extra.place")
         == {"01.jpg": "3"}),
    ]


def case_a_subfolder_page_is_one_column(d: pathlib.Path) -> list[tuple[str, bool]]:
    """A subfolder is a blank page: title, text, work in ONE COLUMN.

    Every photograph takes the whole width — all the space there is for
    a picture — and you keep going down. A project is the other
    rhythm, the prototype's: one opener and then pairs. Both are
    asserted, because a change that collapsed everything to one column
    would satisfy the first and quietly ruin the second.

    And no pinning here. Varying widths are travail sélectionné's and
    nowhere else's, so a subfolder's photographs carry no width of
    their own.
    """
    folder = d / "content" / "un-bureau" / "une-serie"
    folder.mkdir()
    (folder / "_index.md").write_text(FRONT.format(
        title="une série", extra='template = "page.html"\n'), encoding="utf-8")
    for n in ("01.jpg", "02.jpg", "03.jpg"):
        shutil.copyfile(ROOT / "kit/photos/01-landscape-1800x1200.jpg", folder / n)
    a_project(d, photographs=3)  # a project of ours, not hers
    ok, log = build(d)
    sub = page(d, "un-bureau/une-serie/index.html")
    project = page(d, "un-bureau/un-projet/index.html")
    return [
        ("builds", ok),
        ("every photograph on a subfolder page takes the whole width",
         sub.count('class="proj-open"') == 3),
        ("so there is no pairs container on it at all",
         "proj-pairs" not in sub),
        ("and nothing on it is pinned — that is the road's business",
         "--w:" not in sub and "--x:" not in sub and "--r:" not in sub),
        # REVERSED with the rhythm: a project is this same page now.
        # The expectation is kept rather than deleted because the thing
        # it guards is still worth guarding — that both kinds of thing
        # on a desk reach the SAME page, which is the whole ask.
        # Not a count: grocery list holds six photographs today and may
        # hold ten tomorrow. What is asserted is the SHAPE — the same
        # shape the subfolder above has.
        ("and a PROJECT is the very same page, not a second rhythm",
         'class="proj-open"' in project
         and "proj-pairs" not in project and "proj-fig" not in project),
        ("the canvas is on travail sélectionné and on nothing else",
         'class="canvas"' in page(d, "travail-selectionne/index.html")
         and 'class="canvas"' not in sub
         and 'class="canvas"' not in page(d, "un-bureau/index.html")),
    ]


def case_the_sheet_has_buttons(d: pathlib.Path) -> list[tuple[str, bool]]:
    """Four buttons that change the STATE of her text, never a word.

    Bold, italic and two sizes — the toolbar every plain editor has
    had for thirty years, and each one a class on the sheet. The promise is the second half: these
    cannot edit. That is asserted against the source rather than
    guessed, because "it only toggles a class" is true right up until
    somebody adds a feature.

    They are also asserted to be absent without a script. A row of
    controls that cannot work is worse than no row, and `html.js` is
    set before first paint precisely so this can be decided in CSS.
    """
    ok, log = build(d)
    home = page(d, "index.html")
    win = re.search(r'<dialog class="win win-about".*?</dialog>', home, re.S)
    strip = re.search(r'<div class="sheet-tools">.*?</div>',
                      win.group(0) if win else "", re.S)

    css = (d / "static" / "css" / "site.css").read_text(encoding="utf-8")
    # WITHOUT THE MEDIA QUERIES, for the bound below. A first version
    # searched the whole file for `.doc-scroll { … max-height }` and
    # found the PHONE rule — so deleting the desktop bound entirely
    # left the expectation passing.
    plain_css = re.sub(r"@media[^{]*\{(?:[^{}]|\{[^{}]*\})*\}", "", css)
    css = re.sub(r"/\*.*?\*/", " ", css, flags=re.S)
    rules = {}
    for sel, body in re.findall(r"([^{}]+)\{([^{}]*)\}", css):
        rules.setdefault(sel.strip(), []).append(body)

    src = (d / "src" / "desk.ts").read_text(encoding="utf-8") if (d / "src").exists() \
        else (ROOT / "src" / "desk.ts").read_text(encoding="utf-8")
    start = src.find("The four buttons above about me.txt")
    end = src.find('[data-close]', start)
    block = src[start:end] if start != -1 else ""
    writes = ("innerHTML", "textContent", "innerText", "insertAdjacent",
              "appendChild", "createTextNode", ".remove()")

    return [
        ("builds", ok),
        ("the buttons are in the window, above her words", bool(strip)),
        ("there are four of them",
         bool(strip) and strip.group(0).count("<button") == 4),
        ("bold and italic are states, and say so to a screen reader",
         bool(strip) and strip.group(0).count("aria-pressed") == 2),
        ("every one of them carries a real name — a face of one letter is not one",
         bool(strip) and strip.group(0).count("aria-label=") == 4),
        ("bold and italic reach the text, rather than only lighting the button",
         any("font-weight" in b for sel, bs in rules.items()
             if ".about-sheet.is-bold" in sel for b in bs)
         and any("font-style" in b for sel, bs in rules.items()
                 if ".about-sheet.is-italic" in sel for b in bs)),
        ("the sheet states a resting weight, so bold is a real jump and not one step",
         any("font-weight" in b for b in rules.get(".about-sheet", []))),
        ("bold reaches the paragraphs too, which is where her words are",
         any(".about-sheet.is-bold *" in sel for sel in rules)),
        ("the buttons line up with the portrait and the text, on the left",
         any("justify-content: flex-start" in b
             for b in rules.get(".js .sheet-tools", []))),
        ("and nothing in that window is centred against the rest",
         not any("justify-content: center" in b
                 for b in rules.get(".js .sheet-tools", []))
         and not any("text-align: center" in b
                     for b in rules.get(".about-sheet", []) + rules.get(".about-body", []))),
        ("and each button's face does what the button does",
         '.sheet-tools button[data-style="bold"]' in rules
         and '.sheet-tools button[data-style="italic"]' in rules),
        ("they are hidden when there is no script to work them",
         any("display: none" in b for b in rules.get(".sheet-tools", []))
         and ".js .sheet-tools" in rules),
        ("each language gets its own words, not the French ones twice",
         'aria-label="Gras"' in home
         and 'aria-label="Bold"' in page(d, "en/index.html")),
        ("and nothing in that script can write to her text",
         block != "" and not any(w in block for w in writes)),
    ]


def case_about_is_read_as_a_text_file(d: pathlib.Path) -> list[tuple[str, bool]]:
    """`about me.txt` is a .txt, and is read as one.

    Her prototype shows it as a screenshot of a plain-text editor. The
    window holds a sheet: sunken, monospace, with a caret blinking after
    the last line. Each of those is one declaration, and each is the
    kind of thing that disappears in a refactor without anything else
    noticing — the page still builds and her words are still there.

    The reduced-motion rule is asserted on purpose, and it lives inside
    a media query: a blinking block is exactly what somebody who asked
    for less motion asked to be rid of, and a CSS check that cannot see
    into @media would report this file clean while the rule was gone.
    """
    ok, log = build(d)
    home = page(d, "index.html")
    win = re.search(r'<dialog class="win win-about".*?</dialog>', home, re.S)

    css = (d / "static" / "css" / "site.css").read_text(encoding="utf-8")
    # WITHOUT THE MEDIA QUERIES, for the bound below. A first version
    # searched the whole file for `.doc-scroll { … max-height }` and
    # found the PHONE rule — so deleting the desktop bound entirely
    # left the expectation passing.
    plain_css = re.sub(r"@media[^{]*\{(?:[^{}]|\{[^{}]*\})*\}", "", css)
    css = re.sub(r"/\*.*?\*/", " ", css, flags=re.S)
    rules = {}
    for sel, bodytext in re.findall(r"([^{}]+)\{([^{}]*)\}", css):
        rules.setdefault(sel.strip(), []).append(bodytext)
    sheet = " ".join(rules.get(".about-sheet", []))
    caret = " ".join(rules.get(".about-sheet > :last-child::after", []))

    return [
        ("builds", ok),
        ("her words are on a sheet inside the window",
         bool(win) and 'class="about-sheet"' in win.group(0)),
        ("and they are still her words, not swallowed by the markup",
         bool(win) and "Texte de présentation à venir." in win.group(0)),
        ("the sheet is monospace, from the stack the chrome already uses",
         "var(--font-ui)" in sheet),
        ("it is sunken, so it reads as a document and not a panel",
         "inset" in sheet and "box-shadow" in sheet),
        ("there is a caret after the last line", "animation" in caret),
        ("and it stops blinking for anyone who asked for less motion",
         any("animation: none" in b
             for sel, bodies in rules.items() if "about-sheet" in sel
             for b in bodies)
         and "prefers-reduced-motion" in css),
    ]


def case_a_closed_dialog_stays_closed(d: pathlib.Path) -> list[tuple[str, bool]]:
    """No stylesheet may set `display` on a window that is not open.

    A closed <dialog> is hidden by exactly one rule, and it is in the
    BROWSER's stylesheet: `dialog:not([open]) { display: none }`. Any
    author rule that sets display on the same element beats it —
    whatever the specificity, because author styles win over the user
    agent's. There is no warning. The build is clean, every check here
    was green, and the site opened with every photograph on the desk at
    once, full-screen and stacked, with nothing reachable underneath.

    The dialog class names are read from the built HTML rather than
    typed here, so a window added later is covered without anyone
    remembering this. A rule for something INSIDE a window is fine; it
    is the window's own element that must stay hidden.
    """
    ok, log = build(d)
    dialogs = set()
    for f in (d / "public").rglob("*.html"):
        for cls in re.findall(r'<dialog[^>]*class="([^"]*)"',
                              f.read_text(encoding="utf-8")):
            dialogs.update(cls.split())

    css = (d / "static" / "css" / "site.css").read_text(encoding="utf-8")
    # WITHOUT THE MEDIA QUERIES, for the bound below. A first version
    # searched the whole file for `.doc-scroll { … max-height }` and
    # found the PHONE rule — so deleting the desktop bound entirely
    # left the expectation passing.
    plain_css = re.sub(r"@media[^{]*\{(?:[^{}]|\{[^{}]*\})*\}", "", css)
    css = re.sub(r"/\*.*?\*/", " ", css, flags=re.S)
    # INNERMOST BLOCKS ONLY, which is what reaches inside @media: an
    # @media's own body still contains braces, so it never matches as a
    # rule, and the rules within it do. A check that split on braces
    # instead was blind to every rule in a media query, and that is how
    # a display: none on the editor shipped once before.
    offences = []
    for sel, body in re.findall(r"([^{}]+)\{([^{}]*)\}", css):
        if not re.search(r"(^|[;\s])display\s*:", body):
            continue
        for one in sel.split(","):
            last = re.split(r"[\s>+~]+", one.strip())[-1]
            classes = set(re.findall(r"\.([A-Za-z0-9_-]+)", last))
            if classes & dialogs and "[open]" not in last:
                offences.append(one.strip())

    inside_a_window = [s for s in offences if " " in s]
    return [
        ("builds", ok),
        ("the site really does have windows to check",
         len(dialogs) > 1),
        ("no stylesheet sets display on a window that is not open",
         offences == []),
        ("and the rule did not pass by looking at the wrong thing",
         inside_a_window == []),
    ]


def case_what_macos_leaves_behind(d: pathlib.Path) -> list[tuple[str, bool]]:
    """An AppleDouble file beside her photographs, which stops the build.

    Copy a folder to a USB stick or a non-Mac disk and macOS writes
    `._01.jpg` next to `01.jpg`: an AppleDouble header carrying the
    file's metadata. It is not an image and it has an image's name, so
    every template that lists her photographs hands it to
    `get_image_metadata` and the build stops.

    AND look.py SAYS NOTHING, because it skips hidden files on
    purpose — they are Finder's droppings, not hers. Both halves are
    right alone; together they are a site that will not build and the
    one tool meant to explain it reporting "Nothing to report".

    `ignored_content` in config.toml, so zola never offers them as
    assets and no template can read one. Found by audit 5; see
    specs/the-audit.md.
    """
    g = a_gallery(d)
    (g / "._01.jpg").write_bytes(b"\x00\x05\x16\x07" + b"\x00" * 60)
    (g / ".DS_Store").write_bytes(b"\x00\x00\x00\x01Bud1")
    # and one in a project, which is the other place photographs live
    proj = a_project(d)
    (proj / "._01.jpg").write_bytes(b"\x00\x05\x16\x07" + b"\x00" * 60)
    ok, log = build(d)
    gal = page(d, "une-galerie/index.html")
    shots = re.findall(r'data-shot="([^"]+)"', gal)
    conf = (d / "config.toml").read_text(encoding="utf-8")
    return [
        ("the site still builds with what macOS left behind", ok,),
        ("the rule is one line in config.toml, not one per template",
         "ignored_content" in conf),
        ("no AppleDouble file is shown as a photograph",
         not any(s.startswith("._") for s in shots)),
        ("her own photographs are all still there", len(shots) == 12,
         "{} shots".format(len(shots))),
        # WHAT THE RULE ACTUALLY PROMISES. `ignored_content` governs
        # content/, not static/ — and a `.DS_Store` in static/ is
        # copied out on HER machine and never in CI, which builds from
        # a checkout where gitignore has kept it out. So this asks
        # about the folders her work lives in, which is the whole of
        # what the option can answer for. The first spelling asked
        # about the entire output and failed on a file from static/
        # that has nothing to do with it.
        ("and none of it is copied out beside her work",
         not list((d / "public" / "pellicules").rglob("._*"))
         and not list((d / "public" / "un-bureau").rglob("._*"))
         and not list((d / "public" / "pellicules").rglob(".DS_Store"))),
    ]


def case_finder_droppings(d: pathlib.Path) -> list[tuple[str, bool]]:
    """A .DS_Store under content/ must not stop the preview.

    macOS writes one into every folder a Finder window has been opened
    on. look.py refuses the run on any file under content/ that git is
    ignoring — a good rule, aimed at a real failure: a photograph the
    deploy will never see, in a preview that looks right. A .DS_Store is
    not that. It stopped her preview three times over and told her to
    commit Finder's droppings.

    So the rule has to keep biting on what it is for. Both halves are
    checked here, because a fix that silenced the whole scan would pass
    the first and fail nobody.
    """
    subprocess.run(["git", "init", "-q"], cwd=d, capture_output=True)
    (d / ".gitignore").write_text(".DS_Store\ncontent/brouillon/\n",
                                  encoding="utf-8")
    for where in (".", "un-bureau"):
        (d / "content" / where / ".DS_Store").write_bytes(b"\x00\x01Bud1")

    def look() -> tuple[int, str]:
        r = subprocess.run([sys.executable, "tools/look.py"], cwd=d,
                           capture_output=True, text=True)
        return r.returncode, (r.stdout or "") + (r.stderr or "")

    quiet_code, quiet = look()

    # and now one that really is hers, and really will not deploy
    hers = d / "content" / "brouillon"
    hers.mkdir()
    (hers / "_index.md").write_text(FRONT.format(
        title="brouillon", extra='template = "section.html"\n'), encoding="utf-8")
    loud_code, loud = look()

    return [
        ("a .DS_Store does not refuse the run", quiet_code == 0),
        ("and is not even mentioned", ".DS_Store" not in quiet),
        ("but a content file git is ignoring still refuses", loud_code == 1),
        ("and it is named, so she knows which one",
         "content/brouillon" in loud),
    ]


def case_a_picture_opens_plain(d: pathlib.Path) -> list[tuple[str, bool]]:
    """A photograph opens with nothing around it; a film keeps its frame.

    She asked for the picture plain — no title bar, no close box, no
    bevel. That is a deletion, and a deletion is the easy thing to put
    back by accident, so what the frame used to carry is asserted here
    one piece at a time: the name a screen reader reads, the way out,
    and the step to the page.

    The film is the control. It has controls of its own, a minimise and
    a thought written beside it, so it keeps its bar — and a change that
    strips BOTH would otherwise look exactly like a change that worked.
    """
    p = d / "content" / "un-bureau" / "une-photo"
    p.mkdir()
    (p / "index.md").write_text(FRONT.format(title="une photo.jpg", extra=""),
                                encoding="utf-8")
    shutil.copyfile(ROOT / "kit/photos/01-landscape-1800x1200.jpg", p / "01.jpg")
    q = d / "content" / "un-bureau" / "un-clip"
    q.mkdir()
    (q / "index.md").write_text(FRONT.format(title="un clip.mov", extra=""),
                                encoding="utf-8")
    (q / "clip.mp4").write_bytes(b"\x00\x00\x00\x18ftypmp42")
    ok, log = build(d)
    h = page(d, "un-bureau/index.html")
    pic = re.search(r'<dialog class="win win-preview"[^>]*id="preview-un-bureau-une-photo".*?</dialog>',
                    h, re.S)
    film = re.search(r'<dialog class="win win-film"[^>]*id="film-un-bureau-un-clip".*?</dialog>',
                     h, re.S)
    return [
        ("builds", ok),
        ("the photograph still opens on the desk", bool(pic)),
        ("with no title bar around it",
         bool(pic) and "win-bar" not in pic.group(0)),
        ("no close box and no page button either",
         bool(pic) and "win-expand" not in pic.group(0)
                   and "<button" not in pic.group(0)),
        ("but it still says what it is, for a screen reader",
         bool(pic) and 'aria-label="une photo.jpg"' in pic.group(0)),
        # REVERSED, DELIBERATELY. The picture WAS a link to the
        # project's page — the second step kept when the frame came off
        # in #94, and flagged then as the one judgement call in it.
        # For a photograph lying on a desk there is no second step to
        # want: the page behind it is the same picture with a line of
        # text, and arriving there by clicking the thing you just
        # opened reads as a mistake. One click opens, a click outside
        # closes, the picture does nothing.
        ("the picture is not a link, so clicking it goes nowhere",
         bool(pic) and "<a " not in pic.group(0)),
        ("its page is still reachable without a script, from the icon",
         bool(re.search(r'<a class="icon"[^>]*href="[^"]*un-bureau/une-photo/"', h))),
        ("the film is the control, and keeps its frame",
         bool(film) and "win-bar" in film.group(0)),
        ("nothing on the desk points at a window that is not there",
         dangling(h) == []),
    ]


def case_film_in_a_folder(d: pathlib.Path) -> list[tuple[str, bool]]:
    """A project inside a folder that is now a page.

    The folder used to open a window, and the film's dialog had to be on
    the desk that showed the window. The folder is a page now, and the
    hole that replaces that one is quieter: a project inside it would be
    BUILT and linked from nowhere at all. So the page lists what is
    inside it, and the film plays on its own page.
    """
    a_folder(d, "un-bureau", "un-dossier", children=0)
    q = d / "content" / "un-bureau" / "un-dossier" / "un-film"
    q.mkdir()
    (q / "index.md").write_text(FRONT.format(title="un film.mov", extra=""),
                                encoding="utf-8")
    (q / "clip.mp4").write_bytes(b"\x00\x00\x00\x18ftypmp42")
    (q / "poster.jpg").write_bytes(
        (ROOT / "kit" / "photos" / "01-landscape-1800x1200.jpg").read_bytes())
    # one with a photograph, so a face can be found
    r = d / "content" / "un-bureau" / "un-dossier" / "une-photo"
    r.mkdir()
    (r / "index.md").write_text(FRONT.format(title="une photo.jpg", extra=""),
                                encoding="utf-8")
    shutil.copyfile(ROOT / "kit/photos/01-landscape-1800x1200.jpg", r / "01.jpg")
    # a second photograph in the SAME project: the route must show both,
    # which is the whole change — one face per thing was the old answer
    shutil.copyfile(ROOT / "kit/photos/07-busy-1600x1000.jpg", r / "02.jpg")
    # a third that nothing declares anything about, so the rhythm case
    # has a photograph of its own to be true about
    shutil.copyfile(ROOT / "kit/photos/01-landscape-1800x1200.jpg", r / "03.jpg")
    # and it PLACES one of them by hand, which is the whole point of
    # three columns rather than one. Nothing in the real
    # content had to declare this when the code was written, so without
    # a fixture that does, the path is never executed and the check
    # passes by finding nothing.
    (r / "index.md").write_text(
        # ONE TABLE, TWO KEYS: `03.jpg` asks for a column that does not
        # exist. A three-column grid given `grid-column: 7` does not
        # fail — it grows implicit columns and the whole route becomes
        # seven wide — so the template has to drop it and let the
        # rhythm place the photograph. (Two `[extra.column]` tables in
        # one file is a duplicate-table error and the build says so,
        # which is how this fixture was found to be wrong.)
        '+++\ntitle = "une photo.jpg"\n\n'
        '[extra.column]\n"02.jpg" = 3\n"03.jpg" = 7\n\n'
        # offset and angle are DECLARED and must be IGNORED. She asked
        # for no lean and no way to add one, and "no way to add one" is
        # only true if writing the old keys by hand does nothing — the
        # files still exist in her folders and in older copies.
        '[extra.offset]\n"02.jpg" = -18\n\n'
        '[extra.angle]\n"01.jpg" = 5\n\n'
        # WHAT THE PHOTOGRAPH SHOWS. With no links and no names, this
        # is the only thing on the route a screen reader can reach: the
        # page is otherwise a title, a paragraph and silence. The route
        # hardcoded alt="" until the names came off, so nothing had
        # ever carried this value from front matter to the img.
        '[extra.alt]\n"03.jpg" = "une main sur une table"\n'
        '+++\n\nUn texte.\n', encoding="utf-8")
    # and one with nothing to show at all, which is where a broken
    # picture would appear if the partial assumed there was always one
    s = d / "content" / "un-bureau" / "un-dossier" / "rien"
    s.mkdir()
    (s / "_index.md").write_text(FRONT.format(
        title="rien", extra='template = "page.html"\n'), encoding="utf-8")
    ok, log = build(d)
    folder = page(d, "un-bureau/un-dossier/index.html")
    own = page(d, "un-bureau/un-dossier/un-film/index.html")
    css = (d / "static" / "css" / "site.css").read_text(encoding="utf-8")
    # WITHOUT THE MEDIA QUERIES, for the bound below. A first version
    # searched the whole file for `.doc-scroll { … max-height }` and
    # found the PHONE rule — so deleting the desktop bound entirely
    # left the expectation passing.
    plain_css = re.sub(r"@media[^{]*\{(?:[^{}]|\{[^{}]*\})*\}", "", css)
    css = re.sub(r"/\*.*?\*/", " ", css, flags=re.S)
    rules = {}
    for sel, body in re.findall(r"([^{}]+)\{([^{}]*)\}", css):
        rules.setdefault(sel.strip(), []).append(body)
    # THE ROUTE IS GONE. `travail sélectionné` was the only page in the
    # tree with children, and it is a canvas now — it holds photographs
    # itself and she places each one. So nothing lays out a child any
    # more, and this case keeps the part that outlives the road: the
    # child is BUILT, the film plays on its own page, and the retired
    # keys do nothing if she writes them by hand.
    # See specs/the-canvas.md.
    inside = folder

    return [
        ("builds", ok),
        ("the folder is a page, with no window on the DA desk",
         "win-folder" not in page(d, "un-bureau/index.html")),
        # WHAT THIS ASSERTED, and why it does not any more: every
        # photograph inside a child arrived on a three-column road
        # under this page, each at a column she could choose. Her own
        # selected-work page was measured and does not do that — eight
        # pictures, eight widths, two sharing a vertical band — so the
        # road was replaced by a canvas on the one folder that had one.
        ("nothing lays out a child any more — there is no road",
         'class="proj-route"' not in folder and 'class="stop"' not in folder),
        # AND NOTHING IN THE TREE IS IN THIS POSITION. A folder holds a
        # desktop only on the main desk; made anywhere else it is a
        # page, and a page has no children — so this fixture builds by
        # hand a shape the panel cannot produce. If one ever appears in
        # content/, its photographs would be on no page at all, and
        # this is the expectation that notices.
        ("and no page in the real tree has children to lay out",
         all(not any(c.is_dir() for c in md.parent.iterdir())
             for md in (ROOT / "content").rglob("_index.md")
             if md.parent != ROOT / "content"
             and 'template = "section.html"' not in md.read_text(encoding="utf-8"))),
        # THE RETIRED KEYS. `[extra.column]` joins offset and angle:
        # all three are written in her folders and in older copies, and
        # "there is no way to add one" is only true if writing them by
        # hand does nothing.
        ("a column, an offset and an angle cannot be given at all any more",
         "--c:" not in folder and "--r:" not in folder
         and "--offset" not in folder),
        ("a child that shows no photograph is still built, so the work"
         " is not lost", own != ""),
        ("the film itself is on its own page", "<video" in own),
        ("no page has a dangling window reference",
         all(dangling(f.read_text(encoding="utf-8")) == []
             for f in (d / "public").rglob("*.html"))),
    ]


def case_the_order_is_a_property_not_a_name(d: pathlib.Path) -> list[tuple[str, bool]]:
    """She arranges her photographs, and the SITE comes out in that order.

    THE CASE THAT WAS MISSING TWICE OVER. `reorder` renamed her files
    into 01, 02, 03 … so that zola's alphabetical order was her order,
    and the panel's suite asserted the names it had written. Both of
    those were true while the website did not change at all:

    zola names a resized image from the SOURCE PATH and the resize
    parameters, and keeps the result in `static/processed_images`.
    Rename 03.jpg to 01.jpg and the thumbnail is asked for under a name
    that is already in the cache from the last build — so the page came
    back byte for byte identical and the photographs sprang back to
    where they had been. Nothing short of a build could see it, which
    is why this case builds TWICE and compares the two pages.

    All three displays, because one verb feeds them all and two of them
    agreeing is the shape this project keeps getting wrong:

        gallery.html   pellicules, the grid
        page.html      maison cosette, nine photographs

    And the files are not touched: her names are hers.
    """
    verbs = verbs_on(d)

    # A GALLERY AND A PAGE OF OUR OWN. This reordered `pellicules` and
    # `da/maison-cosette` and then asserted twelve names and "more than
    # two" — so emptying either from the panel failed the case, and
    # `reorder` refuses a list that is not exactly the photographs it
    # has, which turned it into *nothing was refused* failing with no
    # clue why. See a_gallery.
    GAL = "une-galerie"
    PAGE = "un-bureau/une-page"
    a_gallery(d, 12, GAL)
    pool = sorted((ROOT / "kit" / "photos").glob("*.jpg"))
    story = d / "content" / PAGE
    story.mkdir()
    (story / "index.md").write_text(FRONT.format(title="une page", extra=""),
                                    encoding="utf-8")
    for i in range(1, 5):
        (story / "{:02d}.jpg".format(i)).write_bytes(
            pool[(i - 1) % len(pool)].read_bytes())

    def shots() -> list:
        return re.findall(r'data-shot="([^"]+)"',
                          page(d, GAL + "/index.html"))

    def stems(rel: str, cls: str) -> list:
        """The source stem of every resized image in a page, in order.

        A processed image keeps its source's stem — `01.<hash>.webp` —
        which is the only name the route leaves in the HTML: a stop
        there carries no file name and nothing to click, by her ask.
        """
        html = page(d, rel)
        html = html[html.find(cls):] if cls in html else html
        return [u.split(".")[0] for u in
                re.findall(r'/processed_images/([^"\s]+?\.webp)', html)]

    ok_one, log_one = build(d)
    before_grid = shots()
    before_page = stems(PAGE + "/index.html", "proj")
    files_before = sorted(f.name for f in (d / "content" / GAL).iterdir())

    # HER ORDER, which is not alphabetical and not a rotation — a
    # rotation would survive several of the bugs this is here to catch.
    want = ["03.jpg", "01.jpg", "12.jpg"] + \
           [n for n in before_grid if n not in ("03.jpg", "01.jpg", "12.jpg")]
    refused = ""
    try:
        verbs.reorder("content/" + GAL, want)
        verbs.reorder("content/" + PAGE,
                      list(reversed(verbs.photographs_in(story))))
    except verbs.Refused as exc:
        refused = str(exc)

    ok_two, log_two = build(d)
    after_grid = shots()
    after_page = stems(PAGE + "/index.html", "proj")
    files_after = sorted(f.name for f in (d / "content" / GAL).iterdir())
    fm = (d / "content" / GAL / "_index.md").read_text(encoding="utf-8")
    fm_en = (d / "content" / GAL / "_index.en.md").read_text(encoding="utf-8")

    return [
        ("both builds go through", ok_one and ok_two),
        ("nothing was refused", refused == ""),
        # THE ORACLE: the published page, not what the verb returned.
        ("the gallery comes out in her order", after_grid == want),
        ("and it was not already in that order", before_grid != want),
        ("a page's photographs follow it too",
         after_page == list(reversed(before_page))
         # FOUR PHOTOGRAPHS, counted as four. The page offers three
         # candidate widths each, so the raw list is twelve entries —
         # asserting twelve would be asserting how many sizes
         # page.html happens to ship today, which is not what this
         # case is about.
         and len(set(before_page)) == 4),
        # THE ROUTE WAS THE THIRD READER until 2026-11-15, when travail
        # sélectionné became a canvas and took it with it. There a
        # picture carries its own left, top and width, so an order
        # decides nothing — see specs/the-canvas.md, and the case
        # `travail sélectionné is a canvas` for what reads it instead.
        # AND HER NAMES ARE HERS. This is the whole point: a rank is a
        # property, and a property does not touch the files.
        ("not one file was renamed", files_after == files_before),
        ("the rank is written down", '"03.jpg" = 1' in fm),
        ("in every language", '"03.jpg" = 1' in fm_en),
        ("under its own table", "[extra.place]" in fm),
        ("and the header still opens with its fence", fm.startswith("+++\n")),
    ]


def case_a_preview_is_one_picture(d: pathlib.Path) -> list[tuple[str, bool]]:
    """A preview is one screen with one picture on it.

    It used to be "is there a picture at all", and the dialog rendered
    EVERY photograph in the folder — six <img> laid in a flex row with
    `overflow: hidden`, which shows slivers and clips the rest.

    Nothing on either desk was in that position: every photograph
    object holds exactly one, and `grocery list` holds six and carries
    `opens = "page"`. So the suite was green and the failure was one
    photograph away — SHE would have triggered it, by adding to a
    project, which is the worst way for a thing to break.

    Several photographs is a body of work rather than something to
    glance at, so it goes to its page, where they are a column. That
    also makes `opens = "page"` unnecessary for the only project that
    carries it today; the key stays, because a SINGLE photograph may
    still want its page.

    THIS REPLACED `a picture on a desk is one picture`, withdrawn on
    2026-11-13. That case forbade two photographs behind one icon,
    because the second could then be reached only by opening the
    first — true when a desk item's page was a different page, and
    false since every photograph in a folder is shown in a column on
    it. look.py carried the same rule as advice to her and advised one
    folder per photograph, which `grocery list` has never followed and
    has never needed to.
    """
    photo = (ROOT / "kit" / "photos" / "01-landscape-1800x1200.jpg").read_bytes()
    base = d / "content" / "un-bureau"
    for name, n in (("une", 1), ("deux", 2), ("six", 6)):
        q = base / name
        q.mkdir()
        (q / "index.md").write_text(FRONT.format(title=f"{name}.jpg", extra=""))
        for i in range(1, n + 1):
            (q / f"{i:02d}.jpg").write_bytes(photo)
    ok, log = build(d)
    desk = page(d, "un-bureau/index.html")

    def window_of(slug: str) -> str:
        for tag in re.findall(r'<a class="icon".*?>', desk, re.S):
            if f'data-vt="{slug}"' in tag:
                m = re.search(r'data-window="([^"]+)"', tag)
                return m.group(1) if m else ""
        return "NO SUCH ICON"

    one = window_of("un-bureau-une")
    return [
        ("builds", ok),
        ("one photograph opens in place", one.startswith("preview-")),
        ("and the dialog holds exactly that one picture",
         len(re.findall(r"<img", re.search(
             r'<dialog[^>]*id="' + one + r'".*?</dialog>', desk, re.S).group(0))) == 1),
        # TWO IS ALREADY TOO MANY. The boundary is where a rule is got
        # wrong, and "any number of pictures" and "exactly one" differ
        # first at two.
        ("two photographs go to the page instead", window_of("un-bureau-deux") == ""),
        ("and so do six", window_of("un-bureau-six") == ""),
        ("no icon names a dialog that was not written", dangling(desk) == []),
        ("and the page they go to shows every one of them",
         page(d, "un-bureau/six/index.html").count('class="proj-open"') == 6),
    ]


def case_a_photograph_can_ask_for_its_page(d: pathlib.Path) -> list[tuple[str, bool]]:
    """`opens = "page"` on a single photograph, and what it is for.

    A photograph on a desk opens IN PLACE: the picture alone, no frame
    and no title bar, which is what she asked for. Two things follow
    that nobody put together until the object audit:

      the preview carries NO way to the page — the link out was taken
      off deliberately, because arriving at a page by clicking the
      thing you just opened reads as a mistake

      the icon's own href IS the page, and the script intercepts it

    So the paragraph she writes under the +++ of a photograph is
    reachable by nothing on the site. All four photographs on the DA
    desk carry a placeholder sentence today; the day she writes a real
    one, nobody will read it.

    `opens = "page"` is the way out, and until now the panel reported
    the key and could not write it. It can now — this is the half that
    proves the key still does what the panel promises.
    """
    photo = (ROOT / "kit" / "photos" / "01-landscape-1800x1200.jpg").read_bytes()
    base = d / "content" / "un-bureau"
    for name, extra in (("muette", ""), ("bavarde", '[extra]\nopens = "page"\n'),
                        ("explicite", '[extra]\nopens = "image"\n')):
        q = base / name
        q.mkdir()
        (q / "index.md").write_text(FRONT.format(title=f"{name}.jpg", extra=extra))
        (q / "01.jpg").write_bytes(photo)
    ok, log = build(d)
    desk = page(d, "un-bureau/index.html")

    def window_of(slug: str) -> str:
        for tag in re.findall(r'<a class="icon".*?>', desk, re.S):
            if f'data-vt="{slug}"' in tag:
                m = re.search(r'data-window="([^"]+)"', tag)
                return m.group(1) if m else ""
        return "NO SUCH ICON"

    return [
        ("builds", ok),
        ("one photograph opens in place by default",
         window_of("un-bureau-muette").startswith("preview-")),
        ('and `opens = "page"` sends the same thing to its page instead',
         window_of("un-bureau-bavarde") == ""),
        # THE DEFAULT, WRITTEN OUT. The panel writes "image" rather than
        # taking the line away, so it can show the switch without
        # guessing. The templates have to treat it as the default they
        # always meant — an absent key and this must agree.
        ('`opens = "image"` means the same as saying nothing',
         window_of("un-bureau-explicite").startswith("preview-")),
        ("no icon names a dialog that was not written", dangling(desk) == []),
        # AND THE REASON THE KEY EXISTS AT ALL: her words are on the
        # page and nowhere else. If a preview ever carries them, or a
        # way to them, this check should be revisited rather than the
        # key — but today it is the only route.
        ("her words are on the page",
         "Un texte." in page(d, "un-bureau/bavarde/index.html")),
        ("and are nowhere inside the preview that replaces it",
         "Un texte." not in re.search(
             r'<dialog[^>]*id="' + window_of("un-bureau-muette") + r'".*?</dialog>',
             desk, re.S).group(0)),
    ]


def case_what_the_panel_writes_zola_reads(d: pathlib.Path) -> list[tuple[str, bool]]:
    """Rename something in the panel; the site must still build.

    THIS IS THE ONE THAT WAS MISSING. The panel's own suite checks what
    a verb WRITES; nothing ever handed the result to zola. So a verb
    could produce a file that looked right to every assertion we had
    and that zola refused, and the first to find out was Bernardo with
    a broken preview.

    What it found the day it was written: `retitle` ate the newline
    after the opening `+++`.

        +++\ntitle = "myBureau"   ->   +++title = "myStudio"

    `set_key` anchored its pattern with `^\s*`, and `\s` matches a
    newline. The header handed over by frontmatter.parts() BEGINS with
    the newline that follows the opening fence, so the pattern matched
    backwards over it and the replacement did not put it back. With
    re.M the `^` was already doing the anchoring; the `\s*` was pure
    damage.

    It bit whichever key sits on the FIRST line of a header — and in
    every content file here that key is `title`, so every rename was
    one. `content/_index.en.md` is the file it was found on, twice,
    which is the file the comment in verbs.atomic() names as the
    unexplained one. This is the explanation.

    Renaming is the first thing anybody does with a panel like this.
    """
    verbs = verbs_on(d)

    # EVERY FILE WHOSE FIRST HEADER LINE IS A KEY A VERB WRITES, which
    # is every content file on the site: `title` is always first.
    renamed, refused_by_gate = [], []
    for lang in ("fr", "en"):
        try:
            verbs.retitle("content", lang, "myStudio" if lang == "en" else "monBureau")
            renamed.append(lang)
        except verbs.Refused as exc:
            refused_by_gate.append(str(exc))
    home = (d / "content" / "_index.en.md").read_text(encoding="utf-8")
    ok, log = build(d)

    return [
        ("the rename goes through at all", renamed == ["fr", "en"],),
        ("and nothing was refused on the way", refused_by_gate == []),
        # THE SHAPE, named rather than inferred from the build: a build
        # can fail for a hundred reasons and this says which one.
        ("the opening fence still has its own line",
         home.startswith("+++\n")),
        ("the new name is really in the file", 'title = "myStudio"' in home),
        ("the keys below it are untouched",
         'template = "index.html"' in home),
        ("the load-bearing comments in that header survive",
         "Folders and files come from the filesystem" in home),
        # AND THE ORACLE. Everything above can hold while zola still
        # refuses the file; only zola's opinion settles it.
        ("and zola reads what the panel wrote", ok, ),
    ]


def case_a_body_is_shown_or_not_offered(d: pathlib.Path) -> list[tuple[str, bool]]:
    """Which templates render her words, and which never do.

    Every content file has a body under the `+++`, and the panel used
    to offer a box for it on every object. Two templates render one:
    `page.html`, and `index.html` by putting it inside the about
    window. `section.html` and `gallery.html` contain no `.content` at
    all — so on DA, on graphic design and on pellicules she could type
    a paragraph, watch it save, and find it on no page of the site.

    THE PANEL NOW HIDES THE BOX on those, which means the panel depends
    on this. Add `{{ section.content }}` to section.html and the box
    would be the thing that is wrong, with nothing saying so. This case
    is what notices.

    Asked of the BUILD, with a marker per template, because that is how
    the thing was found. Reading the templates for the word `content`
    would pass on a comment.
    """
    marks = {
        "content/un-bureau/_index.md": "MARQUEDESK",
        "content/pellicules/_index.md": "MARQUEGALERIE",
        "content/travail-selectionne/_index.md": "MARQUEPAGE",
        "content/_index.md": "MARQUEACCUEIL",
    }
    for rel, mark in marks.items():
        f = d / rel
        f.write_text(f.read_text(encoding="utf-8").rstrip() + "\n\n" + mark + "\n",
                     encoding="utf-8")
    ok, log = build(d)
    html = "".join(f.read_text(encoding="utf-8")
                   for f in (d / "public").rglob("*.html"))

    return [
        ("builds", ok),
        # NOWHERE AT ALL — not on the desk, not on any other page.
        ("a desk shows her words on no page of the site",
         "MARQUEDESK" not in html),
        ("and neither does a gallery", "MARQUEGALERIE" not in html),
        # THE CONTROL. If no marker arrived anywhere, the three above
        # would hold because the fixture never worked.
        ("while a folder-page shows them, which is why it keeps the box",
         "MARQUEPAGE" in html),
        ("and the home page shows them, inside the about window",
         "MARQUEACCUEIL" in html),
        # INSIDE THE SHEET, not merely somewhere on the home page. The
        # body arrives wrapped in <p>, so a regex demanding the marker
        # immediately after the tag fails on markup that is correct.
        ("the about window is where they land, not the desk itself",
         "MARQUEACCUEIL" in re.search(
             r'class="about-sheet".*?</div>', page(d, "index.html"), re.S).group(0)),
    ]


def case_a_photograph_opens_at_full_resolution(d: pathlib.Path) -> list[tuple[str, bool]]:
    """Clicking a photograph must not make it worse.

    The preview and the gallery's shot are the only FULL-SCREEN
    pictures on the site — `width: 100vw; height: 100dvh`, with the
    image filling it. Both were served from ONE source: 1100 for the
    desks, 1600 for the gallery, with no `srcset` and no `sizes`.

    Her photographs are 1800 wide. So 1100 threw away 39 per cent of
    one, and a retina laptop then drew what was left across about 2800
    device pixels. The client found it in a minute: drop a photograph
    in, the preview looks right, click it and the quality falls over.

    AND THE OTHER DIRECTION. The gallery asked 1600 of photographs
    1100, 1200 and 1400 wide — nine of its twelve — so every upright
    one was upscaled at build time, paying bytes for invented pixels.

    THE TEST IS THE MARKUP AGAINST ITSELF. `width=` on the img is the
    original's intrinsic width, written from get_image_metadata, so
    every candidate in the srcset can be compared against it without
    this check needing its own image reader.
    """
    # CHOSEN BY MEASURING, never by filename. This named
    # `pellicules/05.jpg` as "the 1800-wide one" — and she reorders her
    # gallery from the panel, which RENAMES the files. One drag and 05
    # was a 1400 square, so the expectation about an 1800-wide
    # photograph was asking about a photograph that was no longer
    # there. Her content is live; a fixture may not assume which of her
    # files is which.
    #
    # AND NOW IT DOES NOT READ HER FOLDER AT ALL. Measuring was the
    # right instinct and not enough: `pool[-1]` on an empty list is an
    # IndexError, so emptying pellicules — a thing the panel exists to
    # let her do — would stop the suite with no expectation named. The
    # kit is ours, generated by tools/kit.py, and spans 400 to 2400.
    pool = sorted((jpeg_width(f), f) for f in
                  (ROOT / "kit" / "photos").glob("*.jpg"))
    pool = [(w, f) for w, f in pool if w]
    widest = pool[-1]
    narrowest = pool[0]
    base = d / "content" / "un-bureau"
    for name, (w, src) in (("large", widest), ("petite", narrowest)):
        q = base / name
        q.mkdir()
        (q / "index.md").write_text(FRONT.format(title=f"{name}.jpg", extra=""))
        (q / "01.jpg").write_bytes(src.read_bytes())
    # A GALLERY OF OURS BESIDE THE TWO PROJECTS THIS CASE BUILDS, so
    # the count below is a number this case chose. It read her
    # pellicules and asked for twelve full-screen pictures; twelve is a
    # fact about her folder, and she empties it from the panel.
    a_gallery(d)
    ok, log = build(d)
    desk = page(d, "un-bureau/index.html")
    shots = re.findall(r'<dialog[^>]*class="[^"]*win-preview[^"]*".*?</dialog>',
                       desk + page(d, "une-galerie/index.html"), re.S)

    def served(url: str) -> int:
        f = d / "public" / "processed_images" / url.split("/")[-1]
        return webp_width(f) if f.is_file() else 0

    def imgs(html: str) -> list:
        """(intrinsic width, [served widths], tag) for every img in it.

        The served widths are READ FROM THE FILES, not from the
        srcset's own claims — and the `src` counts too, which is what
        catches a single source that was upscaled.
        """
        out = []
        for tag in re.findall(r"<img[^>]*>", html, re.S):
            w = re.search(r'width="(\d+)"', tag)
            if not w:
                continue
            urls = re.findall(r'(\S+\.webp)', tag)
            cands = sorted({served(u) for u in urls} - {0})
            out.append((int(w.group(1)), cands, tag))
        return out

    every = [row for s in shots for row in imgs(s)]

    def srcset_of(slug: str) -> list:
        m = re.search(r'<dialog[^>]*id="preview-un-bureau-' + slug + r'".*?</dialog>',
                      desk, re.S)
        return imgs(m.group(0))[0] if m else (0, [], "")

    big_w, big_cands, big_tag = srcset_of("large")
    small_w, small_cands, small_tag = srcset_of("petite")
    want_big, want_small = widest[0], narrowest[0]

    return [
        ("builds", ok),
        ("there are full-screen pictures to check at all", len(every) >= 12,
         "{} of them".format(len(every))),
        # NOTHING ABOVE THE ORIGINAL, anywhere. This is the upscaling
        # half, and it is the one that was silently costing bytes.
        # EVERY FILE IT POINTS AT, src included, measured on disk. The
        # first version of this read the srcset's own `w` claims, so a
        # single upscaled source — exactly what the gallery had — was
        # invisible to it and the break passed.
        ("no full-screen picture is served above its own size",
         all(all(c <= w for c in cands) for w, cands, _ in every)),
        # AND NOTHING FAR BELOW IT on a screen that can show more.
        ("the widest photograph she has is offered in full",
         big_cands != [] and max(big_cands) == min(want_big, 2400)),
        ("and an upright one is served at its own width, not stretched",
         all(max(cands) <= w for w, cands, _ in every if cands)),
        ("and says how much of the screen it fills, or the browser cannot choose",
         'sizes="100vw"' in big_tag),
        ("every full-screen picture offers all of itself it can",
         all(max(cands) == min(w, 2400) for w, cands, _ in every if cands)),
        # A 1000-WIDE ONE HAS NOTHING MORE TO GIVE, so it carries one
        # source at its own width rather than a second that is the same
        # file under another name.
        ("one with nothing more to give carries a single source",
         len(small_cands) == 1 and small_cands[0] == want_small
         and small_w == want_small),
        # THE WIDE ONES ARE THE POINT: without this, a template serving
        # everything at 320px would satisfy "nothing above the
        # original" perfectly.
        ("the fixture really holds a photograph wider than the base",
         want_big > 1100),
    ]


def case_the_guide_describes_the_site_that_exists(d: pathlib.Path) -> list[tuple[str, bool]]:
    """GUIDE.fr.md is her path. It had fallen a month behind the panel.

    Audit 7 found it describing a workflow the panel had replaced:
    duplicate a folder in the Finder, rename `03.jpg` to `01.jpg` to
    change which photograph opens the page, put an `icon.png` beside
    the content file. All three were true once. The first is now the
    long way round, and the other two are simply false — the order is
    a property she drags, and the face is one of three slots.

    And it never mentioned `travail sélectionné` AT ALL: a whole page
    she composes by hand, four pull requests of work, absent from the
    one document written for her.

    THE RULE THIS KEEPS. Every folder on the main desktop is something
    she can open and edit, so every one of them has to be named in the
    guide. That is mechanical, and it is exactly the kind of rot that
    is invisible from inside the code: nothing breaks, the site builds,
    and the document quietly stops matching the tool.

    It does not check that the WORDS are right — nothing can. It checks
    that a thing she can touch is not missing from the page that tells
    her how.
    """
    guide = (ROOT / "GUIDE.fr.md").read_text(encoding="utf-8")
    missing, named = [], []
    # HER OWN FOLDERS, from the real tree. The sandbox now carries two
    # bureaus of ours so that no case has to borrow one of hers — and
    # this case is the one place that would then demand the GUIDE
    # mention them. What it is about is her site against her guide.
    for md in sorted((ROOT / "content").glob("*/_index.md")):
        title = re.search(r'^\s*title\s*=\s*"([^"]+)"',
                          md.read_text(encoding="utf-8"), re.M)
        if title is None:
            continue
        name = title.group(1)
        (named if name.lower() in guide.lower() else missing).append(name)
    # the claims that went stale, kept out by name
    stale = [s for s in ("ordre de leur nom", "ordre des noms")
             if s in guide]
    return [
        # WHILE THE DEMONSTRATION IS THE SITE. The guide is written for
        # her, in French, and names the folders the demo has. On a fork
        # with somebody's own bureaus this fails about a file that is
        # not theirs to edit, and failing costs them the deploy. See
        # still_the_demonstration.
        ("every folder on the main desktop is named in the guide"
         if still_the_demonstration() else
         "the content is no longer the demonstration, so the guide was"
         " NOT held to it — everything else here was",
         missing == [] if still_the_demonstration() else True,
         "missing: " + ", ".join(missing)),
        # THREE OF THE DEMONSTRATION'S FOLDERS ARE NAMED IN IT. On
        # somebody's own content the guide names none of theirs, and
        # that is the point of the guard above rather than a failure.
        ("and there are some to find, so this is not vacuous"
         if still_the_demonstration() else
         "and the guide was not held to content that is not the"
         " demonstration's",
         len(named) >= 3 if still_the_demonstration() else True,
         "named: {}".format(named)),
        ("the guide no longer promises an order by file name", stale == []),
        ("it tells her how to arrange photographs by dragging",
         "glisser les photos" in guide),
        ("and what to do when the panel stops writing after a pull",
         "n'écrit plus" in guide),
    ]


def case_the_site_is_set_in_one_typeface(d: pathlib.Path) -> list[tuple[str, bool]]:
    """One value sets the whole site, and a font she downloaded works.

    Her ask was not "give me a list" — it was *she downloads it and
    the UI does not have it; I would like to make sure that the UI
    accepts it.* So what matters is that an arbitrary file off the
    internet reaches the page with the right `format()` word, which
    is the one thing a browser cannot be wrong about: given
    `format("woff2")` for a `.ttf` it discards the face and the page
    has no type on it at all.

    The second half is the reason this is cheap: every rule in the
    stylesheet points at `--font-display`, `--font-body` or
    `--font-ui`, and nothing below the TYPE SYSTEM block names a
    typeface. So "choose the font" is one value in one place, and
    this asserts that it stays that way.
    """
    css = (d / "static" / "css" / "site.css").read_text(encoding="utf-8")
    head = css[:css.index("/* ---- FACES ---- */")] + css[
        css.index("/* ---- FACES ---- */"):css.index(":root {")]
    below = css[css.index(":root {"):]
    bare = re.sub(r"/\*.*?\*/", " ", below, flags=re.S)
    # a typeface named anywhere but in the roles themselves
    roles = re.search(r"--font-display:[^;]*;\s*--font-body:[^;]*;\s*"
                      r"--font-ui:[^;]*;", bare, re.S)
    rest = bare.replace(roles.group(0), "") if roles else bare
    # FILTERED IN PYTHON, not by a lookahead. `font-family:\s*(?!var\()`
    # backtracks: when the lookahead fails after `\s*` has eaten the
    # space, the engine retries with zero spaces and the lookahead then
    # sees " var(" and passes. Every role in the file came back as a
    # violation of itself.
    named = [v.strip() for v in re.findall(r'font-family:([^;]+);', rest)
             if not v.strip().startswith("var(")]

    # and now her own, dropped in and built
    face = d / "static" / "fonts" / "custom"
    face.mkdir(parents=True, exist_ok=True)
    (face / "face.ttf").write_bytes(b"\x00\x01\x00\x00" + b"\x00" * 900)
    conf = d / "config.toml"
    conf.write_text(conf.read_text(encoding="utf-8")
                    .replace('typeface = "inter-tight"',
                             'typeface = "custom"\ntypeface_file = "face.ttf"'),
                    encoding="utf-8")
    a_project(d)                 # a page of ours to read the type off
    ok, log = build(d)
    home = page(d, "index.html")
    project = page(d, "un-bureau/un-projet/index.html")
    return [
        ("builds with a typeface she dropped in", ok),
        ("the page declares it", "@font-face" in home and "la sienne" in home),
        # THE FORMAT WORD, which is the one thing a browser cannot be
        # wrong about: told `woff2` for a `.ttf` it discards the face.
        ("with the format word her file actually needs",
         'format("truetype")' in home),
        ("and it is set on every page, not only the home desk",
         "la sienne" in project),
        ("the roles are what the stylesheet points at",
         bool(roles)),
        ("and nothing below them names a typeface of its own",
         named == [], str(named[:2])),
    ]


def case_nothing_is_fetched_from_anywhere_else(d: pathlib.Path) -> list[tuple[str, bool]]:
    """No runtime dependency on the frontend. It is law, and it had no guard.

    From the repository's own CLAUDE.md: *stdlib and native platform
    features before dependencies. No runtime dependencies on the
    frontend — that is a constraint, not a preference.*

    Audit 6 added a `<script src="https://cdn.example.com/x.js">` to
    base.html and every suite stayed green. The policy below would
    have blocked it in a browser, silently — the feature would simply
    not work, which is the hardest failure to report.

    And the POLICY itself had no guard either: removing the whole
    Content-Security-Policy meta was noticed by nothing.

    Checked on the BUILT pages rather than the templates, because what
    matters is what reaches her visitors, and a url can arrive through
    config.toml or a content file as easily as through markup.
    """
    ok, log = build(d)
    mine = (d / "config.toml").read_text(encoding="utf-8")
    base = re.search(r'base_url\s*=\s*"([^"]+)"', mine)
    endpoint = re.search(r'endpoint\s*=\s*"([^"]+)"', mine)
    allowed = {u for u in (base and base.group(1), endpoint and endpoint.group(1)) if u}

    off_site, without_policy = [], []
    for p in sorted((d / "public").rglob("*.html")):
        h = p.read_text(encoding="utf-8", errors="replace")
        if "Content-Security-Policy" not in h:
            without_policy.append(str(p.relative_to(d / "public")))
        # WHAT THE BROWSER GOES AND FETCHES, which is not the same as
        # what it can navigate to. Her footer links to Instagram and
        # YouTube; those are hyperlinks, and a hyperlink is not a
        # dependency. A `<script src>` or a `<link href>` is. The first
        # spelling of this counted both and failed on her own social
        # links, which would have taught me to loosen the rule rather
        # than aim it.
        for m in re.finditer(
                r'<(?:script|link|img|iframe|video|audio|source|track|embed)\b[^>]*?'
                r'\b(?:src|href)="(https?://[^"]+)"', h):
            u = m.group(1)
            if not any(u.startswith(a) for a in allowed):
                off_site.append("%s: %s" % (p.relative_to(d / "public"), u[:48]))
    return [
        ("builds", ok),
        ("every page carries the content security policy",
         without_policy == []),
        ("the policy allows only this site and the contact endpoint",
         "default-src 'self'" in page(d, "index.html")),
        ("nothing on any page is fetched from somewhere else",
         off_site == []),
    ]


def case_every_cursor_is_one_we_drew(d: pathlib.Path) -> list[tuple[str, bool]]:
    """No page quietly wears the system's own pointer.

    The whole look rests on four drawn cursors — arrow, point, open,
    grab. They are given to `body`, to `a, button, summary,
    [role="button"]`, and to `.icon, .win-bar`, which is every element
    that is pointed at or picked up.

    AND ANY RULE WITH A CLASS IN IT BEATS THEM. `.grid .shot` is an
    <a>, and it carried `cursor: pointer` — so the gallery, the one
    page that is nothing but photographs to click, showed the system
    arrow instead of the drawn hand. The client found it.
    `.win-film.is-mini .win-bar` had the same line and nobody did,
    because a minimised film is a corner of one page.

    So: every `cursor` declaration in the stylesheet names one of our
    files, with ONE exception written down here rather than left to be
    rediscovered — a text field, for which nothing was drawn.
    """
    css = (d / "static" / "css" / "site.css").read_text(encoding="utf-8")
    bare = (d / "static" / "img" / "cursors")
    # every `cursor:` declaration, with the selector it sits under
    rules = []
    for sel, body in re.findall(r"([^{}]+)\{([^{}]*)\}", css):
        for decl in re.findall(r"cursor\s*:([^;}]*)", body):
            rules.append((sel.strip().splitlines()[-1].strip(), decl.strip()))
    ALLOWED_PLAIN = {"input, textarea"}
    naked = [(s, v) for s, v in rules
             if "cursors/" not in v and s not in ALLOWED_PLAIN]
    return [
        ("the drawn cursors are all there",
         bare.is_dir()
         and {f.stem for f in bare.glob("*.png")}
         >= {"arrow", "point", "open", "grab", "no"}),
        ("every cursor rule names one of them: " + (str(naked) or "none bare"),
         naked == []),
        # THE CONTROL: a stylesheet with no cursor rules at all would
        # satisfy the line above perfectly.
        ("and there are really cursor rules to check",
         len(rules) >= 8),
        ("a text field is the one exception, and it is spelled out",
         any(s == "input, textarea" for s, _ in rules)),
        # AND THE TWO THAT WERE WRONG, named so a reader knows which
        # pages to look at if this ever fails again.
        ("the gallery's photographs wear the drawn hand",
         not re.search(r"\.grid \.shot\s*\{[^}]*cursor\s*:\s*pointer", css)),
        # THE PLAIN DECLARATION, not the @supports twin. A first
        # version searched the whole file and matched the image-set
        # copy, so putting `cursor: pointer` back in the plain rule
        # left it passing — the general check above was the only thing
        # that caught it.
        ("and so does a minimised film's bar",
         bool(re.search(r"\.win-film\.is-mini \.win-bar\s*\{[^}]*cursors/point",
                        re.sub(r"@supports[^{]*\{(?:[^{}]|\{[^{}]*\})*\}",
                               "", css)))),
    ]


def case_a_desk_says_which_desk_it_is(d: pathlib.Path) -> list[tuple[str, bool]]:
    """What the page tells the PANEL, which no visitor ever sees.

    `data-desk` on a surface, `data-shot` on a gallery's thumbnails.

    THE ONE THING ON THE SITE PUT THERE FOR THE PANEL. She right-clicks
    a desk and gets a menu of what may be made there — a folder on the
    main desktop, a photo or a film or a page inside one — and that
    answer depends on WHICH desk she clicked.

    The page says so. The alternative was the panel reading the url and
    mapping it back, which means knowing about the language prefix and
    the base url in a second place: `/en/da/` and `/da/` are the same
    desk, and `base_url` moves when the repository is renamed.

    So the attribute is load-bearing for the panel and invisible on the
    site, which is exactly the kind of thing that gets deleted as
    unused. Removing it breaks no page and no check except this one.
    """
    a_gallery(d)
    ok, log = build(d)
    home = page(d, "index.html")
    da = page(d, "un-bureau/index.html")
    en = page(d, "en/un-bureau/index.html")
    gal = page(d, "une-galerie/index.html")

    def said(html: str) -> str:
        m = re.search(r'<main class="desk"[^>]*data-desk="([^"]*)"', html)
        return m.group(1) if m else ""

    return [
        ("builds", ok),
        ("the main desktop says it is content/", said(home) == "content/"),
        ("a bureau says which one it is", said(da) == "content/un-bureau/"),
        # THE SAME DESK IN BOTH LANGUAGES. A url cannot say this
        # without knowing the prefix; `colocated_path` has no language
        # in it, so the two agree by construction.
        ("and says the same in English, where the url does not",
         said(en) == said(da) and said(en) != ""),
        # A GALLERY HAS NO SURFACE, so there is nothing to right-click
        # and nothing to create — `new_project` refuses a project there
        # and the menu offers nothing.
        ("a gallery has no desk at all, so nothing is offered on one",
         'class="desk"' not in gal),
        # AND THE GALLERY SAYS WHICH FILE EACH THUMBNAIL IS, for the
        # same reason and the same panel: a drag in there becomes a
        # `reorder`, and `reorder` refuses a list that is not exactly
        # the photographs it has. The href carries a slug and the
        # dialog's bar carries the name, but reading a slug back to a
        # filename is a guess.
        ("every photograph in the gallery says which file it is",
         len(re.findall(r'data-shot="([^"]+)"', gal)) == 12,
         gal[:160]),
        ("and what it says is the file, not a slug of it",
         all((d / "content" / "une-galerie" / n).is_file()
             for n in re.findall(r'data-shot="([^"]+)"', gal))),
        ("and every path it names is a real folder under content/",
         all((d / p.rstrip("/")).is_dir()
             for p in (said(home), said(da)) if p)),
    ]


def case_a_dead_click(d: pathlib.Path) -> list[tuple[str, bool]]:
    """An icon that names a window nobody rendered.

    `dangling()` has been asserted on nearly every case here since the
    folder windows went, and it never caught this — because no fixture
    held the shape that triggers it. The check was right and the
    content was missing, which is the quietest way for a suite to be
    green and wrong.

    THE SHAPE: a folder whose only image is one of OURS. _icon.html
    asked "is there an image that is not icon.*" and _preview.html
    asked "is there an image that is not icon, poster or wallpaper" —
    the second being the real question, the first borrowed from the
    face chooser, which answers something else. So the icon pointed at
    a dialog _preview.html had refused to write.

    Both arrangements are reachable without anybody doing anything
    strange:

      a film whose video is deleted keeps its poster.jpg
      a desk converted to a folder keeps its wallpaper.jpg

    And it was worse than a click that opens nothing: desk.js called
    preventDefault() before looking for the dialog, so the icon did not
    even fall through to its own page. That order is reversed now, so
    the floor under any future disagreement is "it navigates".
    """
    photo = (ROOT / "kit" / "photos" / "01-landscape-1800x1200.jpg").read_bytes()
    base = d / "content" / "un-bureau"
    for name, files in (("sans-film", ("poster.jpg",)),
                        ("mur", ("wallpaper.jpg",)),
                        ("vraie", ("01.jpg",))):
        q = base / name
        q.mkdir()
        (q / "index.md").write_text(FRONT.format(title=f"{name}.jpg", extra=""))
        for f in files:
            (q / f).write_bytes(photo)
    ok, log = build(d)
    desk = page(d, "un-bureau/index.html")

    def window_of(slug: str) -> str:
        m = re.search(r'<a class="icon[^"]*"[^>]*data-vt="' + slug + r'"[^>]*>',
                      desk, re.S)
        if not m:
            # the attributes span lines; find the tag, then read it
            for tag in re.findall(r'<a class="icon".*?>', desk, re.S):
                if f'data-vt="{slug}"' in tag:
                    m2 = re.search(r'data-window="([^"]+)"', tag)
                    return m2.group(1) if m2 else ""
            return "NO SUCH ICON"
        m2 = re.search(r'data-window="([^"]+)"', m.group(0))
        return m2.group(1) if m2 else ""

    return [
        ("builds", ok),
        ("nothing on the desk names a window that was never rendered",
         dangling(desk) == []),
        ("a film whose video is gone goes to its page, not nowhere",
         window_of("un-bureau-sans-film") == ""),
        ("and a folder left holding a wallpaper does too",
         window_of("un-bureau-mur") == ""),
        # WITHOUT THIS THE THREE ABOVE PASS BY SHOWING NOTHING AT ALL.
        # A rule that previews nothing anywhere satisfies every one of
        # them; the control is what makes them mean "only these two".
        ("while a real photograph still opens in place",
         window_of("un-bureau-vraie").startswith("preview-")),
        ("and the dialog it names is really there",
         f'id="{window_of("un-bureau-vraie")}"' in desk),
        # The script half of this — that an icon naming a window which
        # is not there NAVIGATES rather than doing nothing — is in
        # desk-check.mjs, which runs the real desk.js and clicks. A
        # regex here matched `getElementById … preventDefault` in an
        # unrelated handler and could not fail.
    ]


def case_what_she_throws_away_stops_being_served(
        d: pathlib.Path) -> list[tuple[str, bool]]:
    """She bins a photograph. The preview must stop showing it.

    REPORTED BY BERNARDO, 2026-12-09, and the panel was not at fault:
    `remove_image` moved the file to the bin correctly and the journal
    recorded it. It was `zola serve` that went on serving the picture,
    because it watches modification times and a file LEAVING a folder
    changes nobody's. His running preview served thirteen photographs
    in pellicules while a fresh build served twelve.

    What she sees is worse than a stale page: she throws something
    away, the panel says *jetée*, and the site disagrees with the panel
    until she quits and double-clicks preview.command again. The panel
    is judged on how long until she sees it — this was never.

    `nudge` has existed for this blind spot since `move` hit it. The
    only thing wrong was that `remove_image` did not call it.

    THE ORACLE IS A RUNNING SERVER, not a build. A build cannot fail
    this way, which is exactly why no case here had ever caught it.
    """
    photo = (ROOT / "kit" / "photos" / "01-landscape-1800x1200.jpg").read_bytes()
    g = d / "content" / "une-pellicule"
    g.mkdir()
    (g / "_index.md").write_text(
        '+++\ntitle = "une pellicule"\ntemplate = "gallery.html"\n\n'
        '[extra]\nkind = "folder"\n+++\n', encoding="utf-8")
    for i in (1, 2, 3):
        (g / "{:02d}.jpg".format(i)).write_bytes(photo)

    verbs = verbs_on(d)
    out = []
    with serving(d) as get:
        first = until(get, "une-pellicule/", lambda h: "03.jpg" in h)
        out.append(("the preview shows all three to begin with",
                    first.count('data-shot="') == 3, first[:200]))

        verbs.remove_image("content/une-pellicule", "03.jpg")
        out.append(("the file really is out of the folder",
                    not (g / "03.jpg").exists()))

        after = until(get, "une-pellicule/",
                      lambda h: h and 'data-shot="03.jpg"' not in h)
        # THE WHOLE CASE. Without the nudge this is still three, and
        # every other assertion in this file still passes.
        out.append(("and the preview stops showing the one she binned",
                    'data-shot="03.jpg"' not in after,
                    "still serving 03.jpg after 20s"))
        out.append(("the other two are untouched",
                    after.count('data-shot="') == 2, after[:200]))
    return out


def case_a_face_she_drew_is_drawn_as_a_drawing(
        d: pathlib.Path) -> list[tuple[str, bool]]:
    """She drops her own folder drawing. Two things must happen.

    REPORTED BY BERNARDO, 2026-12-09: the first thing he tried on this
    engine was giving `graphic design` a folder he had drawn, and it
    arrived on the desk half again as big as the folders beside it.

    OURS RESERVE MARGINS INSIDE THEIR SQUARE — `folder.svg` draws at
    x 10..150, y 37..130 of a 160 box, so 87.5% by 58% of what the icon
    has. A file she drops has none: his filled 96.8% by 100% of its own
    frame, and `is-photo` then gave it the icon's whole width. 1.10x
    wider, 1.38x taller, one and a half times the area.

    AND THE BUILD WAS A LOTTERY, which nobody had noticed because it
    takes a FOLDER with a dropped face to show it. A translated section
    reports its colocated assets prefixed — `/en/graphic-design/icon.png`
    — and `get_image_metadata` raced zola putting that per-language copy
    in place and lost five times in six. Her preview serves French and
    renders perfectly; the build that publishes the site fails. What she
    would see is her site quietly not updating any more.

    A page's assets come back unprefixed in both languages, which is why
    a project with a photograph for a face never showed this.
    """
    verbs = verbs_on(d)
    # HER DRAWING IS A PNG, and the whole point is that it is not an SVG
    # of ours — so draw one. A 2x2 PNG written byte by byte, like
    # TINY_GIF above and for the same reason: the bytes are ours and
    # identical on every machine.
    png = TINY_PNG
    photo = (ROOT / "kit" / "photos" / "01-landscape-1800x1200.jpg").read_bytes()

    verbs.set_icon("content/un-autre-bureau", "drawn.png", png, "folder")
    # A PROJECT AND A FILM OF OURS. These were `da/theodora-01` and
    # `da/junes-cry`: the case is about which SLOT a dropped file
    # fills, not about which of her projects still exist.
    a_project(d, "un-bureau", "une-photo")
    a_film(d, "un-bureau", "un-film", poster=False)
    verbs.set_icon("content/un-bureau/une-photo", "shot.jpg", photo, "photo")
    verbs.set_icon("content/un-bureau/un-film", "anim.gif", TINY_GIF, "gif")
    ok, log = build(d)

    def img(rel: str, slug: str) -> str:
        m = re.search(r'<a class="icon"[^>]*' + slug + r'[^>]*>\s*(<img[^>]*>)',
                      page(d, rel))
        return m.group(1) if m else ""

    hers = img("index.html", "un-autre-bureau")
    hers_en = img("en/index.html", "un-autre-bureau")
    shot = img("un-bureau/index.html", "une-photo")
    moving = img("un-bureau/index.html", "un-film")
    css = (d / "static" / "css" / "site.css").read_text(encoding="utf-8")
    rule = re.search(r"\.icon img\.is-drawn\s*\{([^}]*)\}", css)
    body = rule.group(1) if rule else ""

    return [
        # THE ONE THAT WAS FLAKY. Deterministic now; before the prefix
        # was stripped this failed about five runs in six.
        ("the site builds at all with a drawn face on a folder", ok, log[-400:]),
        ("her drawing is drawn as a drawing", 'class="is-drawn"' in hers, hers),
        ("so it is not given a photograph's treatment",
         "is-photo" not in hers, hers),
        # The stylesheet is the other half: the markup can be perfect
        # while the cascade is what breaks it.
        ("and the stylesheet has somewhere to put it", bool(rule)),
        ("in our folder's square", "aspect-ratio" in body and "1 / 1" in body, body),
        ("at our folder's margins", "padding" in body, body),
        ("with no box shadow, which a drawing's transparent corners"
         " would wear as a rectangle", "box-shadow" not in body, body),
        # ONE FILE, NOT ONE PER LANGUAGE — and the url proves it, because
        # a /en/ path here is exactly what the build was racing on.
        ("both languages point at the same picture",
         hers != "" and hers == hers_en, hers_en),
        ("and at nothing under /en/", "/en/" not in hers_en, hers_en),
        # THE WEIGHT. This path served a file of hers raw.
        ("her drawing goes through the resize pipeline",
         "processed_images" in hers or "webp" in hers, hers),
        # AND THE THINGS THAT MUST NOT CHANGE.
        ("a photograph she drops is still her work",
         'class="is-photo"' in shot, shot),
        ("and is resized too, which it never was",
         "processed_images" in shot or "webp" in shot, shot),
        ("a GIF is left alone, because a resized GIF stops moving",
         ".gif" in moving and "webp" not in moving, moving),
    ]


def case_the_canvas_serves_a_retina_screen(
        d: pathlib.Path) -> list[tuple[str, bool]]:
    """Her canvas on a screen with twice the pixels.

    THE ONE PAGE THAT SERVED A SINGLE WIDTH. The gallery, the project
    page and the desk's preview have all shipped a 1x and a 2x since
    they were written; `selection.html` shipped `one`. A photograph
    drawn at 880 CSS px from an 880px file is soft on the Mac she works
    on, and this is the page called *travail sélectionné*.

    Found by measuring what the page serves rather than by reading it:
    her 13MB file arrived as a 52.8KB webp, which is the pipeline
    working — and then only ever at 1x.

    WHAT MUST NOT HAPPEN while fixing it: paying bytes for pixels that
    were invented. `resize_image` will upscale an 8px drawing to 2400
    without complaining, so the second candidate is capped to the
    file's own width, and when there is no second candidate to offer
    there is no `srcset` at all.
    """
    photo = (ROOT / "kit" / "photos" / "01-landscape-1800x1200.jpg").read_bytes()
    c = d / "content" / "une-toile"
    c.mkdir()
    (c / "_index.md").write_text(
        '+++\ntitle = "une toile"\ntemplate = "selection.html"\n\n'
        '[extra]\nkind = "folder"\n\n[extra.shot]\n'
        '"01.jpg" = { left = 10, top = 0, width = 55 }\n'
        '"02.png" = { left = 70, top = 10, width = 20 }\n+++\n',
        encoding="utf-8")
    (c / "01.jpg").write_bytes(photo)          # 1800px wide
    (c / "02.png").write_bytes(TINY_PNG)       # 8px wide: nothing to offer
    ok, log = build(d)
    html = page(d, "une-toile/index.html")
    big = re.search(r'<img[^>]+01\.[^>]+>', html)
    small = re.search(r'<img[^>]+02\.[^>]+>', html)
    big, small = (big.group(0) if big else ""), (small.group(0) if small else "")
    pair = re.search(r'srcset="[^"]*?(\d+)w,[^"]*?(\d+)w"', big)
    one, two = (int(pair.group(1)), int(pair.group(2))) if pair else (0, 0)

    return [
        ("builds", ok, log[-300:]),
        ("a photograph wide enough to have a second size is offered one",
         bool(pair), big),
        # 55% of the canvas is 880 CSS px, and twice that is 1760 —
        # under both the engine's 2400 ceiling and the file's 1800.
        ("the first candidate is the width it is drawn at", one == 880, big),
        ("the second is twice that", two == 1760, big),
        ("and never wider than the file itself", two <= 1800, big),
        ("the browser is told how wide it will be drawn",
         'sizes="' in big and "55vw" in big, big),
        ("and what a phone does with it instead, which is not 55% of"
         " anything", "max-width: 52rem" in big, big),
        # NO INVENTED PIXELS. An 8px drawing has no second size, so it
        # is offered none rather than one scaled up to 2400.
        ("a picture with nothing more to give is offered no srcset",
         small != "" and "srcset" not in small, small),
    ]


def case_a_photograph_she_drops_can_be_moved(
        d: pathlib.Path) -> list[tuple[str, bool]]:
    """She drops a photograph on the canvas. She can then move it.

    REPORTED BY BERNARDO, 2026-12-11. He kept one placeholder, dropped
    two photographs of his own, and they arrived FULL WIDTH with no way
    to move them. Clearing every placeholder out first and dropping the
    same two worked perfectly.

    TWO THINGS MET. `_next_number` names a new photograph after the
    highest number already in the folder, so with `08.jpg` still there
    his became `09` and `10` — names the composition does not mention,
    so they arrived unplaced. And the unplaced default was the full
    width, which is the ONE width nothing can be dragged from:
    `place_shot` clamps `left` so `left + width` never passes 100, so
    at width 100 the only legal left is 0 and every sideways drag
    sprang back. Clear the folder first and the new files are named
    `01` and `02`, which the composition DOES mention, so they land on
    the old coordinates and drag.

    Same two photographs, opposite behaviour, nothing on screen to say
    why. This case holds the width where the page states it, and the
    panel's suite holds the half about dragging.
    """
    photo = (ROOT / "kit/photos/01-landscape-1800x1200.jpg").read_bytes()
    here = d / "content" / "une-toile"
    here.mkdir()
    # A COMPOSITION WITH A HOLE IN IT, which is what his folder was: a
    # table naming files that are gone, and files the table never names.
    for lang in ("", ".en"):
        (here / "_index{}.md".format(lang)).write_text(
            '+++\ntitle = "une toile"\ntemplate = "selection.html"\n\n'
            '[extra]\nkind = "folder"\nband = false\n\n[extra.shot]\n'
            '"01.jpg" = { left = 30, top = 0, width = 55 }\n'
            '"02.jpg" = { left = 2, top = 48, width = 28 }\n+++\n',
            encoding="utf-8")
    (here / "02.jpg").write_bytes(photo)      # one the table names
    (here / "09.jpg").write_bytes(photo)      # two it does not
    (here / "10.jpg").write_bytes(photo)
    ok, log = build(d)
    html = page(d, "une-toile/index.html")
    put = {}
    for m in re.finditer(r'data-shot="([^"]+)"[^>]*?style="([^"]*)"', html, re.S):
        v = dict(re.findall(r'--([\w-]+)\s*:\s*([^;"]+)', m.group(2)))
        put[m.group(1)] = (float(v.get("x", -1)), float(v.get("y", -1)),
                           float(v.get("w", -1)))

    def room(name: str) -> float:
        """How far she could drag it sideways before the clamp bites."""
        return 100 - put.get(name, (0, 0, 100))[2]

    return [
        ("builds", ok, log[-200:]),
        ("the one the composition names is where she put it",
         put.get("02.jpg") == (2.0, 48.0, 28.0), str(put.get("02.jpg"))),
        ("the ones it does not name are on the page at all",
         "09.jpg" in put and "10.jpg" in put, str(sorted(put))),
        # THE BUG. At width 100 this number is zero, and zero is the
        # whole of what he reported: nothing to drag it across.
        ("and each of them has somewhere to be dragged to",
         room("09.jpg") > 0 and room("10.jpg") > 0,
         "room: {} and {}".format(room("09.jpg"), room("10.jpg"))),
        ("they are not full width, which is the width that cannot move",
         put["09.jpg"][2] < 100 and put["10.jpg"][2] < 100, str(put)),
        ("they sit in from the edge, so the drag has room both ways",
         put["09.jpg"][0] > 0, str(put["09.jpg"])),
        # AND THEY DO NOT LAND ON HER WORK. Below everything, in order.
        ("neither covers the picture she placed",
         put["09.jpg"][1] > put["02.jpg"][1] and put["10.jpg"][1] > put["09.jpg"][1],
         str(put)),
        # THE TWO PASSES OF THE TEMPLATE SET THESE NUMBERS SEPARATELY —
        # one measures the page's height, one renders. Drift between
        # them is invisible on screen until the page is the wrong
        # length, so the width is read back here.
        ("both unplaced pictures arrive at the same width",
         put["09.jpg"][2] == put["10.jpg"][2], str(put)),
    ]


def case_nothing_on_the_canvas_disappears(
        d: pathlib.Path) -> list[tuple[str, bool]]:
    """Four ways the canvas could hide a photograph of hers.

    FOUND REVIEWING FOR THE FAMILY of the bug in #198 — *this one was
    horrible* — where a dropped photograph arrived at a width from
    which nothing could be dragged. The family is: **a state that is
    legal to write and impossible to use.**

    1. AN UNPLACED PHOTOGRAPH LANDED ON HER WORK. It took its place
       from `tall + 6`, the bottom of everything SEEN SO FAR, so a
       photograph the composition does not name went below its
       predecessors and across any placed picture that sorted after
       it. His were `09` and `10`, which sort last — the only reason
       they stacked below.
    2. A GIF WAS FLATTENED. Everything here goes through
       `resize_image`, which hands back a still, while the desk
       protects `icon.gif` deliberately (#187, #192). His decision:
       serve it whole and let `look.py` mind the weight.
    3. `poster.jpg` WAS NOWHERE — not on the page, not in the panel.
       `not_photographs` reserves `poster`, `wallpaper` and `about`
       everywhere, and on a page that holds photographs none of them
       means anything. His decision: only `icon` stays ours there.
    4. The three numbers are clamped by the panel and by nothing else,
       and the guide invites her to edit these files by hand —
       `tools/look.py` owns that one; `look.py reads a composition` is
       the case for it.
    """
    photo = (ROOT / "kit/photos/01-landscape-1800x1200.jpg").read_bytes()
    gif = (ROOT / "kit/icons/icon-loop.gif").read_bytes()
    here = d / "content" / "une-toile"
    here.mkdir()
    for lang in ("", ".en"):
        (here / "_index{}.md".format(lang)).write_text(
            '+++\ntitle = "une toile"\ntemplate = "selection.html"\n\n'
            '[extra]\nkind = "folder"\nband = false\n\n[extra.shot]\n'
            # placed, and it sorts AFTER the unplaced one on purpose
            '"50-placee.jpg" = { left = 30, top = 0, width = 55 }\n+++\n',
            encoding="utf-8")
    (here / "00-jamais-placee.jpg").write_bytes(photo)   # sorts first
    (here / "50-placee.jpg").write_bytes(photo)
    (here / "60-bouge.gif").write_bytes(gif)
    (here / "poster.jpg").write_bytes(photo)
    ok, log = build(d)
    html = page(d, "une-toile/index.html")
    put, src = {}, {}
    for m in re.finditer(r'data-shot="([^"]+)"[^>]*?style="([^"]*)"', html, re.S):
        v = dict(re.findall(r'--([\w-]+)\s*:\s*([^;"]+)', m.group(2)))
        put[m.group(1)] = (float(v["x"]), float(v["y"]), float(v["w"]))
    for m in re.finditer(r'data-shot="([^"]+)"[^>]*>\s*<img[^>]*src="([^"]+)"',
                         html, re.S):
        src[m.group(1)] = m.group(2).split("/")[-1]

    def bottom(name, aspect=1200 / 1800):
        x, y, w = put[name]
        return y + w * aspect

    return [
        ("builds", ok, log[-200:]),
        # 1. BELOW EVERYTHING, whatever order the folder is listed in.
        ("a photograph the composition does not name is below all of it",
         put["00-jamais-placee.jpg"][1] >= bottom("50-placee.jpg"), str(put)),
        ("so it cannot land on top of work she placed",
         put["00-jamais-placee.jpg"][1] > put["50-placee.jpg"][1], str(put)),
        # 2. A GIF KEEPS MOVING.
        ("a GIF is served whole, so it is still a GIF",
         src.get("60-bouge.gif", "").endswith(".gif"), str(src)),
        ("and it is offered no second size, because there is one file",
         'srcset="{}'.format(src.get("60-bouge.gif")) not in html),
        ("while a photograph beside it still goes through the resizer",
         src.get("50-placee.jpg", "").endswith(".webp"), str(src)),
        # 3. A RESERVED NAME IS JUST A NAME HERE.
        ("a photograph she called poster.jpg is on the page",
         "poster.jpg" in put, str(sorted(put))),
        ("and it is resized like any other photograph of hers",
         src.get("poster.jpg", "").endswith(".webp"), str(src)),
        # AND `icon` IS STILL OURS, or the folder's face would be shown
        # twice: once as the icon on the desk and once as her work.
        ("but `icon` is still ours, so a face is not also a photograph",
         "icon.jpg" not in put and "icon.png" not in put, str(sorted(put))),
    ]


def case_look_reads_a_composition(d: pathlib.Path) -> list[tuple[str, bool]]:
    """`look.py` says when a composition cannot be seen.

    The three numbers are clamped by the panel and by NOTHING ELSE —
    and `GUIDE.fr.md` tells her she can edit these files by hand, so a
    text editor walks straight past the clamp. Typed in TextEdit this
    builds clean and `look.py` said *nothing to report*:

        "08.jpg" = { left = 90, top = -40, width = 0 }

    a photograph of no width, off the right edge, above the top of the
    page. look.py is the tool whose whole job is to say what builds and
    then quietly does nothing, so this is its work.

    AND THE WEIGHT OF A GIF, which is the price of serving it whole so
    it keeps moving: nothing stands between her and a ten-megabyte
    page.
    """
    photo = (ROOT / "kit/photos/01-landscape-1800x1200.jpg").read_bytes()
    here = d / "content" / "une-toile"
    here.mkdir()
    (here / "_index.md").write_text(
        '+++\ntitle = "une toile"\ntemplate = "selection.html"\n\n'
        '[extra]\nkind = "folder"\nband = false\n\n[extra.shot]\n'
        '"01.jpg" = { left = 90, top = -40, width = 0 }\n'
        '"02.jpg" = { left = 80, top = 10, width = 40 }\n'
        '"partie.jpg" = { left = 10, top = 10, width = 30 }\n'
        '"03.jpg" = { left = 10, top = 10, width = 140 }\n+++\n',
        encoding="utf-8")
    for n in ("01.jpg", "02.jpg", "03.jpg"):
        (here / n).write_bytes(photo)
    (here / "lourd.gif").write_bytes(
        (ROOT / "kit/icons/icon-loop.gif").read_bytes() + b"\x00" * (3 << 20))
    said = subprocess.run([sys.executable, str(d / "tools/look.py")], cwd=d,
                          capture_output=True, text=True).stdout
    return [
        ("it notices a photograph drawn at no width at all",
         "width = 0" in said and "invisible" in said, said[:300]),
        ("and one hanging off the edge of the page",
         "off the edge" in said and "80" in said, said[:300]),
        ("and one wider than the page itself",
         "wider than the page" in said, said[:300]),
        ("and one above the top, where nothing is drawn",
         "above the top" in said, said[:300]),
        ("and a line for a photograph that is no longer there",
         "partie.jpg" in said and "does nothing" in said, said[:300]),
        # THE PRICE OF A MOVING PICTURE, which is hers to decide once
        # she can see it.
        ("and a GIF heavy enough to matter, since nothing resizes one",
         "lourd.gif" in said and "MB" in said, said[:400]),
        # THE ADVICE IS A COMMAND, NOT AN IDEA. It used to read
        # "tools/gif.py --width makes one", which was true of a GIF that
        # does not exist yet and unusable for the one she is holding —
        # that tool took photographs only. Both paths have to be in the
        # line or she cannot paste it.
        ("and the repair for it is a line she can paste",
         "python3 tools/gif.py" in said
         and "lourd-leger.gif" in said and "une-toile/lourd.gif" in said,
         said[said.find("lourd.gif"):][:300]),
        # EVERY ONE OF THEM OFFERS THE REPAIR, which is look.py's shape:
        # the line under each one says what to do.
        ("each of them says what to do about it",
         said.count("fix:") >= 6, said[:200]),
        # AND IT STILL EXITS 0 — none of this stops the site working.
        ("and none of it is called an error", "stop the site working" in said),
    ]


def case_a_gif_she_already_has_can_be_made_lighter(
        d: pathlib.Path) -> list[tuple[str, bool]]:
    """`gif.shrink` makes a finished GIF lighter without restyling it.

    THE ADVICE EXISTED BEFORE THE TOOL DID. look.py has been telling her
    a heavy GIF is heavy and pointing at `tools/gif.py`, which took
    PHOTOGRAPHS — so for the 34.9 MB file on her own site the advice
    named a tool that could not read it. Her GIF is also the only
    oversized thing a visitor downloads, because one is served whole so
    it keeps moving while prune.py strips every other original.

    WHAT MUST SURVIVE A SHRINK, and each of these is a way it has gone
    wrong somewhere in this repo already:

      the loop        a GIF written without NETSCAPE2.0 plays once and
                      stops, and converters do it silently — this is
                      what kit/wrong/plays-once.gif is kept for
      the frames      scaling must not drop any; `--fps` is the only
                      thing allowed to, and only when she asks
      her timing      the source goes in as a VIDEO STREAM rather than
                      as exploded frames, so its own per-frame delays
                      come through. Reassembling through `make` would
                      flatten them to one `delay` and quietly change
                      the speed she drew it at

    Frames are counted off the Graphic Control Extensions, in the same
    spirit as `_gif_shape` and `loops`: three bytes of the format,
    rather than a dependency.
    """
    if not gif.have_ffmpeg():
        return [("ffmpeg is not on this machine, so the gif shrinker was"
                 " NOT checked — everything else here was", True)]

    def beats(p: pathlib.Path) -> int:
        """How many frames, by its own Graphic Control Extensions."""
        return p.read_bytes().count(b"\x21\xf9\x04")

    big = d / "grande.gif"
    gif.make(big, [ROOT / "kit/photos/01-landscape-1800x1200.jpg",
                   ROOT / "kit/photos/07-busy-1600x1000.jpg",
                   ROOT / "kit/photos/02-portrait-1200x1800.jpg"], width=400)
    small = d / "petite.gif"
    gif.shrink(small, big, width=120)

    # FEWER FRAMES ONLY WHEN SHE ASKS. 3 frames at 1/0.7s apiece is a
    # little over two seconds, so one per second keeps about two.
    dropped = d / "moins.gif"
    gif.shrink(dropped, big, width=120, fps=1)

    # THE ONE KEPT ON THE WRONG SHELF: a GIF that plays once. A shrink
    # writes `-loop 0`, so it comes back looping — worth knowing, since
    # it means this repairs that defect rather than carrying it.
    once = d / "reparee.gif"
    gif.shrink(once, ROOT / "kit" / "wrong" / "plays-once.gif", width=120)

    same = grew = not_a_gif = False
    try:
        gif.shrink(big, big, width=120)
    except gif.Refused:
        same = True
    try:
        # asking for 4000 from a 400-wide source: `scale` upsamples and
        # the result is heavier than what it came from
        gif.shrink(d / "pire.gif", big, width=4000)
    except gif.Refused:
        grew = True
    try:
        gif.shrink(d / "non.gif", ROOT / "kit/photos/01-landscape-1800x1200.jpg")
    except gif.Refused:
        not_a_gif = True

    return [
        ("a finished gif comes back lighter",
         small.stat().st_size < big.stat().st_size,
         "{} -> {}".format(big.stat().st_size, small.stat().st_size)),
        ("at the width that was asked for",
         gif._gif_shape(small)[0] == 120, str(gif._gif_shape(small))),
        ("still looping, which is the whole of what makes it move",
         gif.loops(small)),
        # PRESERVED, not a number. This asserted `== 3` for three
        # photographs and found 4: `make` names the last frame twice on
        # purpose, so the final one does not flash past at the seam.
        # What a shrink owes is whatever the source had, whatever that
        # is — pinning the count was asserting a fact about `make`
        # inside a case about `shrink`.
        ("with every frame kept, because scaling is not editing",
         beats(small) == beats(big) and beats(big) >= 3,
         "{} vs {}".format(beats(small), beats(big))),
        ("and --fps is the one thing that may drop them",
         0 < beats(dropped) < beats(big), str(beats(dropped))),
        # THE DEFECT THIS TOOL CANNOT PASS ON.
        ("a gif that played once comes back in a loop", gif.loops(once)),
        # AND THE THREE REFUSALS, each one a way to lose her only copy
        # or to be told nothing went wrong when it did.
        ("one file cannot be read and written at once", same),
        ("a copy heavier than the original is refused, not written", grew),
        ("and a photograph is not a gif to make lighter", not_a_gif),
        ("nothing was left behind when it refused",
         not (d / "pire.gif").exists() and not (d / "non.gif").exists()),
    ]


def case_the_form_goes_to_whoever_registered_a_key(
        d: pathlib.Path) -> list[tuple[str, bool]]:
    """The contact form carries the key of whoever registered one.

    REPORTED BY BERNARDO, 2026-12-11, from the client's fork. She
    registered her own key with Web3Forms, put it in
    `[extra.contact.real]` exactly as the comment there told her to, and
    pushed — and **every message from her published site still arrived
    in his mailbox.** Her visitors were reaching somebody else, and her
    key sat in the file unused with nothing to say so.

    `base.html` read the real key only when `live = true`, and `live` is
    correctly FALSE on her fork: the site carries noindex and is not
    finished. A key is an ADDRESS, not a launch state.

    So: the real key wins when it is set, the demo key is the fallback,
    and `live` decides the name and the noindex and nothing else. This
    repository's `real` is empty, so the demonstration is untouched.
    """
    cfg = d / "config.toml"
    plain = cfg.read_text(encoding="utf-8")
    MINE, HERS = "demo-key-aaaa", "real-key-bbbb"
    plain = re.sub(r'(\[extra\.contact\.demo\][^\[]*access_key\s*=\s*)"[^"]*"',
                   r'\1"{}"'.format(MINE), plain, flags=re.S)

    def key_in(text: str) -> str:
        """The key the built form posts with, for this config."""
        cfg.write_text(text, encoding="utf-8")
        ok, log = build(d)
        if not ok:
            return "BUILD FAILED: " + log[-120:]
        got = re.search(r'name="access_key" value="([^"]*)"',
                        page(d, "index.html"))
        return got.group(1) if got else "no form on the page"

    def with_real(text: str, key: str) -> str:
        return re.sub(r'(\[extra\.contact\.real\][^\[]*access_key\s*=\s*)"[^"]*"',
                      r'\1"{}"'.format(key), text, flags=re.S)

    def with_live(text: str, on: bool) -> str:
        return re.sub(r"^live = (true|false)", "live = {}".format(
            "true" if on else "false"), text, flags=re.M)

    none_set = key_in(with_live(with_real(plain, ""), False))
    hers_not_live = key_in(with_live(with_real(plain, HERS), False))
    hers_and_live = key_in(with_live(with_real(plain, HERS), True))
    none_but_live = key_in(with_live(with_real(plain, ""), True))

    return [
        # THE BUG. `live` is false on her fork and must stay false.
        ("a registered key is used even while the site says it is a demo",
         hers_not_live == HERS, hers_not_live),
        ("and once the site is live, the same key",
         hers_and_live == HERS, hers_and_live),
        # AND THE DEMONSTRATION IS UNTOUCHED: no real key, so the
        # fallback carries it, whatever `live` says.
        ("with no key registered the form falls back to the demo's",
         none_set == MINE, none_set),
        ("even with live = true, because an empty key is not an address",
         none_but_live == MINE, none_but_live),
        # AND THE FORM IS ACTUALLY THERE in all of it — a page with no
        # form at all would satisfy every line above by accident.
        ("there is a form on the page to carry it",
         all(k in (MINE, HERS) for k in
             (none_set, hers_not_live, hers_and_live, none_but_live)),
         str([none_set, hers_not_live, hers_and_live, none_but_live])),
    ]


CASES = [
    ("a project with no icon", case_no_icon),
    ("PHOTO.JPG in capitals", case_shouting_extension),
    ("the same name in two bureaus", case_same_name_twice),
    ("a new bureau nobody added to the nav", case_new_bureau),
    ("three folders with no x/y", case_no_position),
    ("spaces, an apostrophe and an accent", case_awkward_name),
    ("a project with no images", case_empty_project),
    ("a page added in French only", case_untranslated_page),
    ("the panel sees what the site renders", case_the_panel_sees_what_the_site_renders),
    ("the wallpaper lives in the folder", case_wallpaper_lives_in_the_folder),
    ("a bureau that declares a wallpaper", case_declared_wallpaper),
    ("alt text written in front matter", case_alt_text),
    ("a bureau on the home desk goes to its own page", case_top_level_navigates),
    ("a folder inside a bureau opens its own page", case_second_level_page),
    ("a folder three levels down", case_three_deep),
    ("what a file does when you click it", case_what_a_file_does),
    ("prune keeps what the site asks for", case_prune_keeps_what_the_site_asks_for),
    ("every page can say what it is", case_every_page_can_say_what_it_is),
    ("about me opens as a screen", case_about_is_a_screen),
    ("a document is shown, not downloaded", case_a_document_is_shown),
    ("a film wears its own frame", case_a_film_wears_its_own_frame),
    ("the gallery is a dark room", case_the_gallery_is_a_dark_room),
    ("every photograph in the gallery opens", case_gallery_photographs_open),
    ("the project page is a column", case_the_project_page_is_a_column),
    ("a project wears its own first photograph", case_icon_is_the_work),
    ("a film can ask for its page", case_a_film_can_ask_for_its_page),
    ("only the opener is urgent", case_only_the_opener_is_urgent),
    ("one list of what is not her work", case_one_list_of_what_is_not_her_work),
    ("about me.txt has a face", case_about_has_a_face),
    ("a photograph has no close box", case_a_photograph_has_no_close_box),
    ("a picture fits the screen", case_a_picture_fits_the_screen),
    ("travail sélectionné is a canvas", case_travail_selectionne_is_a_canvas),
    ("the phone agrees with the desk", case_the_phone_agrees_with_the_desk),
    ("a phone desk is not a file list", case_a_phone_desk_is_not_a_file_list),
    ("a phone desk can grow", case_a_phone_desk_can_grow),
    ("a stylesheet with one set of breakpoints", case_one_set_of_breakpoints),
    ("a gif she made loops", case_a_gif_she_made_loops),
    ("an animated icon survives", case_an_animated_icon_survives),
    ("every write goes through the gate", case_every_write_goes_through_the_gate),
    ("the band says what she asked for", case_the_band_says_what_she_asked_for),
    ("the form can be filled on a phone", case_the_form_can_be_filled_on_a_phone),
    ("one reader for the file types", case_one_reader_for_the_file_types),
    ("one module knows what a content file is", case_one_module_knows_what_a_content_file_is),
    ("a subfolder page is one column", case_a_subfolder_page_is_one_column),
    ("the sheet has buttons that cannot edit", case_the_sheet_has_buttons),
    ("about me.txt is read as a text file", case_about_is_read_as_a_text_file),
    ("a closed window stays closed", case_a_closed_dialog_stays_closed),
    ("what macOS leaves behind", case_what_macos_leaves_behind),
    ("a .DS_Store does not stop the preview", case_finder_droppings),
    ("a picture opens plain, a film keeps its frame", case_a_picture_opens_plain),
    ("a project inside a folder that is a page", case_film_in_a_folder),
    ("what the panel writes, zola reads", case_what_the_panel_writes_zola_reads),
    ("a body is shown, or not offered", case_a_body_is_shown_or_not_offered),
    ("a photograph opens at full resolution", case_a_photograph_opens_at_full_resolution),
    ("the site is set in one typeface", case_the_site_is_set_in_one_typeface),
    ("the guide describes the site that exists",
     case_the_guide_describes_the_site_that_exists),
    ("nothing is fetched from anywhere else",
     case_nothing_is_fetched_from_anywhere_else),
    ("every cursor is one we drew", case_every_cursor_is_one_we_drew),
    ("a desk says which desk it is", case_a_desk_says_which_desk_it_is),
    ("a dead click", case_a_dead_click),
    ("a photograph can ask for its page", case_a_photograph_can_ask_for_its_page),
    ("a preview is one picture", case_a_preview_is_one_picture),
    ("the order is a property, not a name",
     case_the_order_is_a_property_not_a_name),
    ("what she throws away stops being served",
     case_what_she_throws_away_stops_being_served),
    ("a face she drew is drawn as a drawing",
     case_a_face_she_drew_is_drawn_as_a_drawing),
    ("the canvas serves a retina screen",
     case_the_canvas_serves_a_retina_screen),
    ("a photograph she drops can be moved",
     case_a_photograph_she_drops_can_be_moved),
    ("nothing on the canvas disappears",
     case_nothing_on_the_canvas_disappears),
    ("look.py reads a composition", case_look_reads_a_composition),
    ("the form goes to whoever registered a key",
     case_the_form_goes_to_whoever_registered_a_key),
    ("a gif among her photographs moves",
     case_a_gif_among_her_photographs_moves),
    ("a gif she already has can be made lighter",
     case_a_gif_she_already_has_can_be_made_lighter),
]


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--keep", action="store_true", help="leave the scratch builds behind")
    args = ap.parse_args()

    failed = 0
    print()
    for name, fn in CASES:
        tmp = pathlib.Path(tempfile.mkdtemp(prefix="mybureau-"))
        try:
            results = fn(site(tmp))
        except Exception as exc:                       # noqa: BLE001
            print(f"  FAIL  {name}\n          raised {exc!r}")
            failed += 1
            continue
        finally:
            if args.keep:
                print(f"        scratch: {tmp}")
            else:
                shutil.rmtree(tmp, ignore_errors=True)

        # A THIRD ELEMENT IS A DETAIL, shown only when the expectation
        # fails — the same shape tools/studio/check.py has always had.
        #
        # It took two tuples, and writing a three-element one ended the
        # whole run with `ValueError: too many values to unpack` and no
        # expectation named. That happened to me three times in two
        # days, which is three times too many for a harness to be
        # strict about something it can simply accept.
        rows = [(r[0], r[1], r[2] if len(r) > 2 else "") for r in results]
        bad = [w for w, held, _ in rows if not held]
        if bad:
            failed += 1
            print(f"  FAIL  {name}")
            for w, held, why in rows:
                print(f"          {'ok ' if held else 'NO '} {w}"
                      + (f"   {why}" if why and not held else ""))
        else:
            print(f"  ok    {name}  ({len(rows)} expectations)")

    total = sum(1 for _ in CASES)
    print(f"\n  {total - failed}/{total} cases hold\n" if failed
          else f"\n  all {total} cases hold\n")
    return 1 if failed else 0


def run() -> int:
    """main(), with a crash reported as a failure rather than only raised.

    A suite that dies partway prints a traceback and NO "FAIL" line, so
    every habit built on reading failures reports a clean run. The
    panel's suite learnt this in audit 1; this one had not, and it
    caught me out again within the hour — a three-element expectation
    tuple, which this harness does not take, ended the run with
    `ValueError: too many values to unpack` and nothing named.
    """
    try:
        return main()
    except BaseException as exc:                    # noqa: BLE001
        import traceback
        traceback.print_exc()
        print("\n  FAIL  the suite stopped before the end: {}: {}"
              .format(type(exc).__name__, exc))
        print("  1 FAILED\n")
        return 1


if __name__ == "__main__":
    raise SystemExit(run())
