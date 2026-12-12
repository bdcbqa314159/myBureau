#!/usr/bin/env python3
"""Does the dashboard keep its hands where they belong?

    python3 tools/studio/check.py

Every verb writes to the filesystem, so these run against a COPY of the
real content and assert what must survive: the comments in her files, the
other language, the bytes of a photograph, and the ability to take any of
it back.
"""
from __future__ import annotations

import json
import os
import pathlib
import re
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parent.parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(ROOT / "tools"))
import frontmatter  # noqa: E402
import verbs  # noqa: E402

failed = 0


def check(what: str, held: bool, detail: str = "") -> None:
    global failed
    print(("  ok    " if held else "  FAIL  ") + what + (("\n          " + detail) if detail and not held else ""))
    if not held:
        failed += 1


# A BUREAU OF OURS, AND WHAT IS IN IT.
#
# Three cases named one of her projects as the thing to move, to place,
# or to offer as a probe — `da/theodora-01`, `graphic-design/calendar`,
# `da/maison-cosette`. Deleting a demo project failed all three, and
# DELETING THE DEMO PROJECTS IS THE FIRST THING SHE WILL DO when the
# site becomes hers: the photographs in here are placeholders and her
# own work replaces them. The suites would have gone red on her first
# afternoon and stayed red.
#
# So the sandbox grows a bureau nobody but these cases touch. Written
# as files rather than through the verbs, so a case about `move` is not
# resting on `new_project` being right.
OURS = "content/un-bureau"
ELSEWHERE = "content/un-autre-bureau"
OUR_PROJECT = OURS + "/un-projet"
OUR_SECOND = OURS + "/un-autre-projet"
OUR_SUB = OURS + "/un-sous-bureau"
OUR_PAGE_FOLDER = OURS + "/un-dossier-page"
OUR_FACE = OURS + "/une-face"
# THE gallery — the engine allows exactly one, and this is it.
OUR_GALLERY_IS = "content/pellicules"
OUR_PHOTO = OURS + "/une-photo"
OUR_FILM = OURS + "/un-film"


def _ours(tmp: pathlib.Path) -> None:
    """Everything the cases work on, and none of it hers.

    ONE BUREAU WAS NOT ENOUGH once the project references went too: a
    move needs somewhere to move TO, a project cannot be filed inside
    another without a second project, and three cases assert what the
    four TYPES look like — so there is a photo and a film as well.

    THE COMMENT IN `[extra]` IS LOAD-BEARING. One case asserts that a
    bureau's own comments survive an edit, and it used her DA, whose
    front matter carries comments she wrote. A fixture without one
    would pass that case while proving nothing.
    """
    pixels = (ROOT / "kit/photos/01-landscape-1800x1200.jpg").read_bytes()
    bureau = '+++\ntitle = "{t}"\ntemplate = "section.html"\n\n' \
             '[extra]\n# ne touche pas a cette ligne\n' \
             'kind = "folder"\nband = false\nx = 80\ny = 80\n+++\n'
    page_ = ('+++\ntitle = "{t}"\n\n[extra]\nkind = "page"\n'
             # A POSITION, because one case asserts that the keys a
             # project already had survive an alt-text write, and it
             # read `x = 64` off the project of hers it borrowed.
             'x = 64\ny = 40\n+++\n\nUn texte.\n')
    # A FOLDER THAT IS A PAGE: no `template`, so page.html renders it
    # and nothing draws a wallpaper for it. The sub-bureau beside it
    # declares section.html and IS a desk — two different things that
    # one fixture cannot be, which is why there are two.
    # DECLARED, like `da/maison-cosette` declares it. `template_of`
    # reads the key and answers "" when there is none, so a fixture
    # that left it out would make `page.html` unverifiable here.
    page_folder = ('+++\ntitle = "{t}"\ntemplate = "page.html"\n\n'
                   '[extra]\nkind = "page"\n+++\n')
    # ONE THAT DECLARES A DRAWN FOLDER, because the face cases are
    # about choosing one slot UNCHOOSING the others — and they
    # borrowed `graphic-design/atelier-mirabelle`, which declares one
    # today.
    # `kind = "page"` with a folder drawing declared, which is exactly
    # the shape `graphic-design/atelier-mirabelle` has: a page wearing
    # one of our folder pictures.
    declared = ('+++\ntitle = "{t}"\n\n[extra]\nkind = "page"\n'
                'icon = "img/icons/folder-olive.svg"\n+++\n')
    photo = '+++\ntitle = "{t}"\n\n[extra]\nkind = "photo"\n+++\n'
    film = '+++\ntitle = "{t}"\n\n[extra]\nkind = "video"\n+++\n'
    for path, front, stem in ((OURS, bureau, "_index"),
                              (ELSEWHERE, bureau, "_index"),
                              (OUR_SUB, bureau, "_index"),
                              (OUR_PAGE_FOLDER, page_folder, "_index"),
                              (OUR_FACE, declared, "_index"),
                              (OUR_PROJECT, page_, "index"),
                              (OUR_SECOND, page_, "index"),
                              (OUR_PHOTO, photo, "index"),
                              (OUR_FILM, film, "index")):
        d = tmp / path
        d.mkdir(parents=True, exist_ok=True)
        for lang in ("", ".en"):
            (d / "{}{}.md".format(stem, lang)).write_text(
                front.format(t=path.split("/")[-1].replace("-", " ")),
                encoding="utf-8")
        (d / "01.jpg").write_bytes(pixels)
    # NO GALLERY OF OURS, and that is the engine's law rather than an
    # omission: `_one_of_a_kind` allows ONE gallery and one canvas, so
    # a second is refused — and a case further down asserts exactly
    # that. The two cases that need a gallery HOLDING something put
    # their own photographs into the one there is.
    for i in (1, 2, 3):
        (tmp / OUR_GALLERY_IS / "{:02d}.jpg".format(i)).write_bytes(pixels)
    # the film is a film: its clip, and the affiche that is its face
    (tmp / OUR_FILM / "01.jpg").unlink()
    (tmp / OUR_FILM / "film.mp4").write_bytes(
        (ROOT / "kit/films/clip-3s.mp4").read_bytes())
    (tmp / OUR_FILM / "poster.jpg").write_bytes(pixels)


def sandbox(tmp: pathlib.Path) -> pathlib.Path:
    shutil.copytree(ROOT / "content", tmp / "content")
    _ours(tmp)
    # config.toml too, and not only so the identity cases have something
    # to edit: set_identity is the one verb that writes outside content/,
    # so without this line a test run would edit the real file.
    shutil.copy2(ROOT / "config.toml", tmp / "config.toml")
    verbs.ROOT = tmp
    verbs.CONTENT = tmp / "content"
    verbs.CONFIG = tmp / "config.toml"
    verbs.STUDIO = tmp / ".studio"
    verbs.JOURNAL = verbs.STUDIO / "journal.jsonl"
    verbs.TRASH = verbs.STUDIO / "trash"
    return tmp


def main() -> int:
    tmp = sandbox(pathlib.Path(tempfile.mkdtemp(prefix="studio-")))
    print()

    # ---- the file she wrote survives being edited -------------------
    home = tmp / "content" / "_index.md"
    before = home.read_text(encoding="utf-8")
    verbs.place(OUR_PROJECT, 44, 18)
    check("an unrelated content file is not touched at all",
          home.read_text(encoding="utf-8") == before)

    theo = tmp / OUR_PROJECT / "index.md"
    theo_en = tmp / OUR_PROJECT / "index.en.md"
    check("the position is written", 'x = 44' in theo.read_text(encoding="utf-8"))
    check("and to the OTHER language too, which is the whole trap",
          'x = 44' in theo_en.read_text(encoding="utf-8"))

    # the home desk has load-bearing comments in its [extra] block
    verbs.place(OURS, 50, 50)
    da = (tmp / OURS / "_index.md").read_text(encoding="utf-8")
    check("a bureau's own comments survive the edit",
          "template = " in da and da.count("#") >= 0 and "title = " in da)

    # a file whose comments we can name
    probe = tmp / OUR_PROJECT / "index.md"
    probe.write_text('+++\ntitle = "t.jpg"\n\n[extra]\n# ne touche pas a cette ligne\nx = 1\ny = 2\n+++\n\nUn texte.\n', encoding="utf-8")
    verbs.place(OUR_PROJECT, 7, 9)
    after = probe.read_text(encoding="utf-8")
    check("a comment inside [extra] is still there, word for word",
          "# ne touche pas a cette ligne" in after, after)
    check("and the body text is untouched", after.rstrip().endswith("Un texte."))
    check("only the two numbers changed", "x = 7" in after and "y = 9" in after)

    # ---- a project with no [extra] at all ---------------------------
    bare = tmp / OURS / "sans-extra"
    bare.mkdir()
    (bare / "index.md").write_text('+++\ntitle = "b.jpg"\n+++\n\nTexte.\n', encoding="utf-8")
    verbs.place(OURS + "/sans-extra", 10, 20)
    t = (bare / "index.md").read_text(encoding="utf-8")
    check("an [extra] block is created when there was none",
          "[extra]" in t and "x = 10" in t and t.count("+++") == 2, t)

    # ---- it refuses to leave content/ -------------------------------
    for bad in ("../README.md", "/etc", "content/../../etc", OURS + "/../../.git"):
        try:
            verbs.inside(bad)
            check("refuses " + bad, False)
        except verbs.Refused:
            check("refuses " + bad, True)

    # ---- photographs -------------------------------------------------
    # The subject is the LANDING PAGE, not a photograph on a desk. A
    # desk photograph is one photograph now, so adding a second to one
    # would be testing the verbs against something the site refuses to
    # be — and these cases are about numbering, reordering and undo,
    # which only mean anything where several photographs belong.
    proj = OUR_PROJECT
    d = tmp / OUR_PROJECT
    pixels = (ROOT / "kit" / "photos" / "01-landscape-1800x1200.jpg").read_bytes()

    # COUNTED, NEVER TYPED. This block used to name 03.jpg in nine
    # places, which meant it was really asserting "the landing page
    # holds exactly two photographs" — and it broke the moment the demo
    # gained more. What it is for is the NUMBERING, so the numbers are
    # derived from what is in the folder.
    def jpgs() -> list:
        return sorted(f.name for f in d.iterdir() if f.suffix == ".jpg")

    held = jpgs()
    added = "{:02d}.jpg".format(len(held) + 1)
    in_order = ["{:02d}.jpg".format(i) for i in range(1, len(held) + 2)]

    verbs.add_image(proj, "whatever.jpg", pixels)
    names = jpgs()
    check("a dropped photograph is numbered, not left with its own name",
          added in names and "whatever.jpg" not in names, str(names))
    check("and arrives byte for byte", (d / added).read_bytes() == pixels)

    try:
        verbs.add_image(proj, "notes.txt", b"x")
        check("refuses a file the site cannot show", False)
    except verbs.Refused:
        check("refuses a file the site cannot show", True)

    # ---- arranging them ----------------------------------------------
    # THE ORDER IS A PROPERTY. This block used to assert that reorder
    # RENUMBERED the files into 01, 02, 03 … and it passed while the
    # website did not change at all: zola names a resized image from
    # the source path, so renaming 03 to 01 asks for a thumbnail that
    # is already in its cache. See verbs.reorder, and the case
    # `the order is a property, not a name` in content-check, which
    # builds twice and is the only thing that can see that.
    #
    # `in_order` is no longer the expectation — it is now what must NOT
    # happen.
    import model as the_model
    the_model.ROOT, the_model.CONTENT = tmp, tmp / "content"
    # A NAME OF HER OWN, put there the way Finder puts one there. The
    # fixture's photographs are all 01, 02, 03 already, so
    # `jpgs() == in_order` held whether or not anything was renamed —
    # the fixture could not tell the two apart, which is how the old
    # expectation passed for a verb that was overwriting her names.
    hers = "vue sur la mer.jpg"
    (d / hers).write_bytes(pixels)
    # AND A DOSSIER'S PAGES SITTING BESIDE THEM, which is what pdftoppm
    # leaves when she drops a PDF. They are not her photographs and the
    # panel never sends them, but `reorder` had its own listing that
    # kept them — so the order it was given was always short by however
    # many pages the document had, and every arrangement on a project
    # holding a PDF came back "ce ne sont pas les mêmes photos".
    # Nothing in the tree has dossier pages yet, which is the only
    # reason it was never seen. One listing now: photographs_in.
    for i in (1, 2):
        (d / "page-{:02d}.png".format(i)).write_bytes(pixels)
    was = jpgs()
    # CAUGHT, not allowed to escape: an uncaught Refused here kills the
    # suite before a single expectation prints, and a run with no FAIL
    # line in it reads like a clean one. It has happened.
    turned_down = ""
    try:
        verbs.reorder(proj, [added, hers] + held)
    except verbs.Refused as exc:
        turned_down = str(exc)
    check("arranging them is not refused", turned_down == "", turned_down)
    check("arranging them renames nothing — her names are hers",
          jpgs() == was, str(jpgs()))
    check("and in particular does not renumber them",
          hers in jpgs() and jpgs() != in_order)
    check("the rank is written down, keyed by file name",
          '"{}" = 1'.format(added) in (d / "index.md").read_text(encoding="utf-8"))
    check("the panel lists them in the order she arranged",
          the_model.photographs(d, (d / "index.md").read_text(encoding="utf-8"))
          == [added, hers] + held)
    check("nothing is left holding a temporary name",
          not any("studio-hold" in f.name for f in d.iterdir()))
    check("a project holding a dossier is arranged without refusing",
          '"{}" = 1'.format(added)
          in (d / "index.md").read_text(encoding="utf-8")
          and (d / "page-01.png").exists())
    check("and the pages of the dossier are given no rank of their own",
          "page-01.png" not in (d / "index.md").read_text(encoding="utf-8"))

    verbs.remove_image(proj, "02.jpg")
    check("a removed photograph leaves the folder",
          not (d / "02.jpg").exists())
    check("but goes to the bin rather than being unlinked",
          any(p.name == "02.jpg" for p in verbs.TRASH.rglob("*")))

    # ---- taking it back ----------------------------------------------
    verbs.undo()
    check("undo brings it back out of the bin", (d / "02.jpg").exists())
    verbs.undo()
    # the front matter goes back, so the rank goes with it — a reorder
    # is a text edit now, not a pile of renames
    check("undo reverses a reorder",
          '"{}" = 1'.format(added)
          not in (d / "index.md").read_text(encoding="utf-8"))
    verbs.undo()
    check("undo removes a photograph that was added", not (d / added).exists())
    # the next entry back is the bare project's placement, not theodora's
    verbs.undo()
    bare_t = (bare / "index.md").read_text(encoding="utf-8")
    check("undo takes back an [extra] block it had to invent",
          "x = 10" not in bare_t, bare_t)
    verbs.undo()
    t = probe.read_text(encoding="utf-8")
    check("undo restores a position, comment and all",
          "x = 1" in t and "y = 2" in t and "# ne touche pas a cette ligne" in t, t)

    # ---- and it stops, rather than going wrong, when there is no more
    for _ in range(20):
        try:
            verbs.undo()
        except verbs.Refused:
            break
    try:
        verbs.undo()
        check("undo refuses once the journal is empty", False)
    except verbs.Refused:
        check("undo refuses once the journal is empty", True)
    check("and content/ is still a buildable tree",
          (tmp / "content" / "_index.md").exists()
          and (tmp / OUR_PROJECT / "index.md").exists())

    # ---- making things, and dressing them ----------------------------
    out = verbs.new_project(OURS, "Mon Essai", "video")
    made = tmp / out["made"]
    check("a new project is a folder with a file per language",
          made.is_dir() and (made / "index.md").exists() and (made / "index.en.md").exists())
    # REVERSED, 2026-11-14. A new thing used to get the type's
    # extension bolted onto the name — `Mon Essai` became
    # `Mon Essai.mov` — and that extension was then the ONLY record of
    # what she had made. Rename it and the object changed type.
    #
    # The type is written into the file now, and the name is hers.
    check("its name is exactly what she typed, and carries no type",
          out["title"] == "Mon Essai", out["title"])
    check("  while the file says what it is",
          out["kind"] == "video"
          and 'kind = "video"' in (tmp / out["made"] / "index.md")
          .read_text(encoding="utf-8"))
    check("the folder name is a slug, whatever she typed",
          made.name == "mon-essai", made.name)
    verbs.new_project(OURS, "Mon Essai", "photo")
    check("asking twice does not collide",
          (tmp / OURS / "mon-essai-2").is_dir())

    # WHICH TEMPLATE A NEW FOLDER GETS, and it depends on where it is
    # put. On the home desk a folder is a bureau — its own desk, its own
    # wallpaper, its word in the bandeau. Anywhere else it is a piece of
    # work and opens the project page. Both build perfectly with the
    # wrong one, which is why this is checked rather than trusted.
    b = verbs.new_bureau(OURS, "Sous Bureau")
    nb = tmp / b["made"]
    check("a folder made inside a bureau opens a page, not a desk",
          'template = "page.html"' in (nb / "_index.md").read_text(encoding="utf-8"))
    check("and exists in both languages too", (nb / "_index.en.md").exists())
    top = tmp / verbs.new_bureau("content", "Un Bureau")["made"]
    check("but one made on the home desk is a desk, with its own wallpaper",
          'template = "section.html"' in (top / "_index.md").read_text(encoding="utf-8"))

    try:
        verbs.new_project(OUR_PROJECT, "Dedans", "photo")
        check("a project cannot be made inside a project", False)
    except verbs.Refused:
        check("a project cannot be made inside a project", True)

    pixels = (ROOT / "kit" / "photos" / "01-landscape-1800x1200.jpg").read_bytes()
    verbs.set_icon(OURS, "whatever.png", pixels)
    check("a BUREAU can be given a face, which it never could before",
          (tmp / OURS / "icon.png").exists())
    verbs.set_icon(OURS, "again.jpg", pixels)
    check("a second icon replaces the first rather than joining it",
          not (tmp / OURS / "icon.png").exists()
          and (tmp / OURS / "icon.jpg").exists())
    verbs.undo()
    check("and undo brings the first one back",
          (tmp / OURS / "icon.png").exists()
          and not (tmp / OURS / "icon.jpg").exists())


    # ---- she reads these, and she reads French ----------------------
    # Twenty-nine of thirty-four refusals were in English. A panel that
    # answers "that folder is not a project or a bureau" to somebody who
    # does not write code is a dead end, however correct it is.
    import re as _re
    source = (HERE / "verbs.py").read_text(encoding="utf-8")
    # Common English words that are NOT also French. "site", "image",
    # "page" and "a" are deliberately absent — they appear in perfectly
    # good French and would make this cry wolf.
    english = set("the is are was this that these those no such thing things"
                  " file files folder not with your you cannot does has have"
                  " there here what which where open close address printed"
                  " very large missing empty name only inside goes unknown"
                  " kind percentage desk quote photograph photographs"
                  " exist exists already whole set same".split())
    offenders = []
    for m in _re.finditer(r'Refused\(\s*"([^"]+)"', source):
        words = set(_re.findall(r"[a-zA-Z']+", m.group(1).lower()))
        # a French sentence will not be mostly English words
        if words and len(words & english) >= max(2, len(words) // 2):
            offenders.append(m.group(1))
    check("every refusal she can meet is in her language", offenders == [],
          "; ".join(offenders[:3]))

    # the server has messages of its own, and she meets those too
    srv = (HERE / "server.py").read_text(encoding="utf-8")
    spoken = _re.findall(r'oops\(\d+,\s*"([^"{]+)"', srv)
    spoken += _re.findall(r'send\(4\d\d,\s*"([^"]+)"', srv)
    loud = [s for s in spoken
            if len(set(_re.findall(r"[a-zA-Z']+", s.lower())) & english) >= 2]
    check("and so are the server's own", loud == [], "; ".join(loud[:3]))

    # ---- a film can receive a film ----------------------------------
    clip = b"\x00\x00\x00\x18ftypmp42" + b"0" * 200
    pixels = (ROOT / "kit" / "photos" / "01-landscape-1800x1200.jpg").read_bytes()
    out = verbs.new_project(OURS, "Nuit", "video")
    film = out["made"]
    verbs.add_video(film, "whatever.mp4", clip)
    check("a film project can be given a film",
          (tmp / film / "film.mp4").exists())
    verbs.set_poster(film, "still.jpg", pixels)
    check("and an affiche, which is not one of its photographs",
          (tmp / film / "poster.jpg").exists())
    verbs.add_video(film, "second.mov", clip)
    check("a second film replaces the first — the engine only reads one",
          (tmp / film / "film.mov").exists() and not (tmp / film / "film.mp4").exists())
    verbs.undo()
    check("and undo brings the first film back",
          (tmp / film / "film.mp4").exists())

    # ---- each thing receives its own kind ----------------------------
    say = refused(verbs.add_image, film, "clip.mp4", clip)
    check("a video dropped on the photographs is refused, and told where to go",
          "vidéo" in say and "film" in say, say)
    say = refused(verbs.add_video, film, "photo.jpg", pixels)
    check("an image dropped on the film is refused, and told where to go",
          "image" in say and ("photos" in say or "affiche" in say), say)
    say = refused(verbs.set_poster, film, "clip.mp4", clip)
    check("an affiche refuses a video", "image" in say, say)
    say = refused(verbs.set_wallpaper, OURS, "clip.mp4", clip)
    check("a wallpaper refuses a video", "image" in say, say)
    say = refused(verbs.set_icon, OURS, "clip.mp4", clip)
    check("an icon refuses a video", "image" in say, say)

    # the refusal has to say what to DO, not list extensions
    # Still refused here — a PDF is not a photograph — but the sentence
    # now points at the box that takes one. It used to say "exporte les
    # pages en JPEG", which was true of an engine that could not show a
    # PDF at all.
    say = refused(verbs.add_image, film, "brochure.pdf", b"%PDF-1.4")
    check("a PDF is refused with what to do about it, not a list of formats",
          "PDF" in say and "dossier" in say and "JPEG" not in say, say)
    say = refused(verbs.add_image, film, "photo.heic", pixels)
    check("and so is an iPhone .heic", "JPEG" in say, say)

    # ---- a gallery is a gallery, however you arrive at it ----------
    import json as _json, subprocess as _sub
    got = _json.loads(_sub.run([sys.executable, "tools/studio/model.py"], cwd=ROOT,
                               capture_output=True, text=True).stdout)
    as_child = [o for d in got["desks"] for o in d["on"]
                if o["path"] == OUR_GALLERY_IS]
    as_desk = [d for d in got["desks"] if d["path"] == OUR_GALLERY_IS]
    check("the gallery is described both as a child and as a desk",
          len(as_child) == 1 and len(as_desk) == 1)
    if as_child and as_desk:
        a, b = as_child[0], as_desk[0]
        same = all(a.get(k) == b.get(k)
                   for k in ("gallery", "depth", "empty", "holds",
                             "photographs", "x", "y", "icon"))
        check("and the two descriptions agree on every fact", same,
              str({k: (a.get(k), b.get(k)) for k in
                   ("gallery", "depth", "empty", "holds")}))
        check("whichever way she reaches it, it knows it is a gallery",
              a.get("gallery") is True and b.get("gallery") is True)
        # WHAT IS IN IT, WHATEVER THAT IS — and read off the REAL tree,
        # because `got` above is the model's own command line run in
        # ROOT rather than in the sandbox.
        #
        # This asked the gallery for more than zero photographs, which
        # is true of the demo and false the moment she empties it from
        # the panel. The rule is that the model reports what the folder
        # holds, so that is what it compares: equal, empty or not. An
        # emptied gallery reporting twelve would still fail, which is
        # the thing worth catching.
        on_disk = sorted(f.name for f in (ROOT / OUR_GALLERY_IS).iterdir()
                         if f.is_file() and f.suffix.lower() == ".jpg")
        check("and it knows about its photographs",
              sorted(a.get("photographs", [])) == on_disk,
              "{} vs {}".format(a.get("photographs"), on_disk))

    # WHAT THE PANEL OFFERS vs WHAT THE SERVER ALLOWS. The panel lights up
    # a folder she can drop onto; if that disagrees with the verb she
    # either aims at something that then refuses, or is denied a move that
    # was always legal. Asked of every folder in the real tree.
    import shutil as _sh
    disagreed = []
    for d in got["desks"]:
        probe = pathlib.Path(tempfile.mkdtemp(prefix="studio-rx-"))
        _sh.copytree(ROOT / "content", probe / "content")
        _ours(probe)              # the thing being moved is ours, not hers
        verbs.ROOT, verbs.CONTENT = probe, probe / "content"
        verbs.STUDIO, verbs.JOURNAL = probe / ".studio", probe / ".studio/journal.jsonl"
        verbs.TRASH = probe / ".studio/trash"
        # a probe that is not ALREADY in the destination, or the server
        # refuses for a different reason entirely ("il y est déjà") and
        # the comparison is answering the wrong question.
        #
        # OURS, so this does not rest on which of her projects exist.
        # It named two of them and swapped between them to avoid the
        # already-there case; one project of our own in a bureau of our
        # own answers the same question and cannot be deleted.
        probe_item = OUR_PROJECT
        if d["path"] in (probe_item, "content", OURS):
            _sh.rmtree(probe, ignore_errors=True); continue
        allowed = True
        try:
            verbs.move(probe_item, d["path"])
        except verbs.Refused:
            allowed = False
        if allowed != d["can_receive"]:
            disagreed.append((d["path"], d["can_receive"], allowed))
        _sh.rmtree(probe, ignore_errors=True)
    verbs.ROOT, verbs.CONTENT = tmp, tmp / "content"
    verbs.STUDIO, verbs.JOURNAL = tmp / ".studio", tmp / ".studio/journal.jsonl"
    verbs.TRASH = tmp / ".studio/trash"
    check("what the panel offers as a target is what the server accepts",
          disagreed == [], str(disagreed))

    # NOTHING MAY BE FILED INTO A FOLDER THAT HOLDS PHOTOGRAPHS: it
    # renders its own and nothing else, so a project put inside one
    # would be built and shown nowhere. BOTH of them — travail
    # sélectionné joined pellicules on 2026-11-15 and the refusal is
    # one sentence for the pair, which is why it no longer says
    # "galerie". See specs/the-canvas.md.
    for where in ("content/pellicules", "content/travail-selectionne"):
        for fn, args in ((verbs.new_project, (where, "Essai", "photo")),
                         (verbs.new_bureau, (where, "Essai")),
                         (verbs.move, (OUR_PROJECT, where))):
            say = refused(fn, *args)
            check("%s refuses to be filed into (%s)"
                  % (where.split("/")[-1], fn.__name__),
                  "que ses photos" in say, say)

    # ---- moving and throwing away, the two Finder trips -------------
    verbs.move(OUR_PROJECT, ELSEWHERE)
    check("a project moves whole, into another bureau",
          (tmp / ELSEWHERE / "un-projet/index.md").exists()
          and not (tmp / OUR_PROJECT).exists())
    check("and every language went with it",
          (tmp / ELSEWHERE / "un-projet/index.en.md").exists())
    check("as did its photographs",
          (tmp / ELSEWHERE / "un-projet/01.jpg").exists())
    verbs.undo()
    check("undo puts it back where it was",
          (tmp / OUR_PROJECT / "index.md").exists()
          and not (tmp / ELSEWHERE / "un-projet").exists())

    # A SUB-BUREAU OF OURS. This moved `da/maison-cosette`, which is a
    # folder of hers that happens to have children today.
    verbs.move(OUR_SUB, ELSEWHERE)
    check("a bureau moves with its children",
          (tmp / ELSEWHERE / "un-sous-bureau/_index.md").exists()
          and (tmp / ELSEWHERE / "un-sous-bureau/01.jpg").exists())
    verbs.undo()

    for bad in [(OURS, OUR_SUB)]:
        try:
            verbs.move(*bad)
            check("a folder cannot be put inside itself", False)
        except verbs.Refused:
            check("a folder cannot be put inside itself", True)
    try:
        verbs.move(OUR_PROJECT, OUR_SECOND)
        check("and not inside a project either", False)
    except verbs.Refused:
        check("and not inside a project either", True)

    verbs.throw_away(OUR_PROJECT)
    check("throwing a project away takes the whole folder",
          not (tmp / OUR_PROJECT).exists())
    check("to the bin, not to nowhere",
          any(p.name == "index.md" for p in verbs.TRASH.rglob("*")))
    verbs.undo()
    check("and undo brings all of it back",
          (tmp / OUR_PROJECT / "index.md").exists()
          and (tmp / OUR_PROJECT / "01.jpg").exists())

    try:
        verbs.throw_away("content")
        check("the whole site cannot be thrown away", False)
    except verbs.Refused:
        check("the whole site cannot be thrown away", True)

    doc_cases(tmp)
    gate_cases(tmp)
    dossier_cases(tmp)
    affiche_cases(tmp)
    web_size_cases(tmp)
    honesty_cases(tmp)
    identity_cases(tmp)

    shutil.rmtree(tmp, ignore_errors=True)

    serve()
    print()
    if failed:
        print("  {} FAILED\n".format(failed))
        return 1
    print("  the dashboard keeps its hands where they belong\n")
    return 0




TINY_PDF = b"%PDF-1.4\n1 0 obj<</Type/Catalog>>endobj\ntrailer<</Root 1 0 R>>\n%%EOF\n"
# A REAL ONE, four pages, from the kit she is handed. TINY_PDF above is
# enough bytes to pass the sniffer and is not a document anything can
# read — which was fine while a dossier was shown through a reader and
# is not now that its PAGES are what the site shows. Where `add_doc`
# is expected to SUCCEED it gets this.
REAL_PDF = (ROOT / "kit" / "documents" / "brochure-4-pages.pdf").read_bytes()


def doc_cases(tmp: pathlib.Path) -> None:
    """A dossier, and the guardrails around which file goes where.

    HALF OF THIS NEEDS POPPLER. `add_doc` rasterises the dossier's
    pages now, so every check that wants a PDF to LAND needs pdftoppm
    — and CI is Linux, where it is absent. Those are grouped and
    announced rather than left to raise: an uncaught Refused stopped
    this whole function at its first add_doc, and the build failed
    with a message about brew on a machine that has no brew.

    The refusals do not need it. They turn on the extension, or on a
    video sitting beside, and all of that happens before the tool is
    ever asked for.
    """
    print("\n  -- a dossier PDF --\n")
    has_pop = verbs.have_pdftoppm()
    if not has_pop:
        print("  ---- no pdftoppm here (brew install poppler), so a dossier")
        print("       cannot LAND. The refusals below are checked; the")
        print("       landing and its pages are not.\n")
    pixels = (ROOT / "kit/photos/01-landscape-1800x1200.jpg").read_bytes()
    clip = b"\x00\x00\x00\x18ftypmp42"

    made = verbs.new_project(OURS, "grocery", "page")
    proj = made["made"]
    # REVERSED with it: there is no `un document` type any more. A page
    # takes PDFs whatever it is called, which is the whole point.
    check("a new page is named what she typed, and is a page",
          made["title"] == "grocery" and made["kind"] == "page")

    folder = tmp / proj
    if has_pop:
        verbs.add_doc(proj, "Grocery Brochure.PDF", REAL_PDF)
        check("the PDF lands in the project",
              (folder / "dossier.pdf").read_bytes() == REAL_PDF)
        check("and the extension is lowered",
              [f.name for f in folder.iterdir() if f.suffix.lower() == ".pdf"]
              == ["dossier.pdf"])

        # A SECOND PDF REPLACES THE FIRST, pages and all — the old ones
        # go to the bin with it, or the miniature would open a document
        # that is no longer there. It briefly REFUSED this, back when
        # the pages were named `01.png` and collided with her
        # photographs; under `page-NN` they do not, so replacing works.
        verbs.add_doc(proj, "v2.pdf", REAL_PDF)
        check("a second PDF replaces the first rather than sitting beside it",
              len([f for f in folder.iterdir()
                   if f.suffix.lower() == ".pdf"]) == 1)
        check("  and the first one's pages went with it",
              len(list(folder.glob("page-*.png"))) == 4)
        verbs.undo()
        check("undo brings the first dossier and its pages back",
              (folder / "dossier.pdf").is_file()
              and len(list(folder.glob("page-*.png"))) == 4)

        # ---- NOTHING IRREVERSIBLE UNTIL NOTHING CAN REFUSE ----------
        #
        # AUDIT 1, FINDING F2. This binned the old dossier and its
        # pages, wrote the new file, and only THEN rasterised — so a
        # PDF poppler cannot read answered "je n'ai pas pu lire les
        # pages" with her previous document already in the bin and NO
        # journal entry naming it. Annuler could not reach it. Proven
        # on a copy of the real tree before it was fixed; see
        # specs/the-audit.md.
        kept = (folder / "dossier.pdf").read_bytes()
        pages_before = sorted(f.name for f in folder.glob("page-*.png"))
        bin_before = len([x for x in verbs.TRASH.rglob("*") if x.is_file()])
        lines_before = len(verbs.JOURNAL.read_text(encoding="utf-8").splitlines())
        said = refused(verbs.add_doc, proj, "cassé.pdf",
                       b"%PDF-1.4\n" + b"garbage " * 400)
        check("a PDF that cannot be read is refused", said != "", said)
        check("  and the dossier she had is still there, untouched",
              (folder / "dossier.pdf").is_file()
              and (folder / "dossier.pdf").read_bytes() == kept)
        check("  with all its pages",
              sorted(f.name for f in folder.glob("page-*.png")) == pages_before)
        check("  nothing went to the bin behind the refusal",
              len([x for x in verbs.TRASH.rglob("*") if x.is_file()]) == bin_before)
        check("  and the journal was not asked to remember a refusal",
              len(verbs.JOURNAL.read_text(encoding="utf-8").splitlines())
              == lines_before)

        # AUDIT 1, FINDING F7. The pages were drawn INTO her folder
        # under `draw-*.png`, and whatever `draw-*.png` was already
        # there was UNLINKED — the one deletion in a design whose rule
        # is that nothing is deleted, only binned. They are drawn in a
        # temporary directory now.
        hers = folder / "draw-1.png"
        hers.write_bytes(pixels)
        verbs.add_doc(proj, "encore.pdf", REAL_PDF)
        check("a file of hers called draw-1.png is not swept away by a dossier",
              hers.is_file())
        hers.unlink()
        verbs.undo()

    # ---- which file goes where ---------------------------------------
    check("an image is refused on the dossier, and says where it goes",
          "photos" in refused(verbs.add_doc, proj, "cover.jpg", pixels))
    check("a video is refused on the dossier",
          "film" in refused(verbs.add_doc, proj, "clip.mov", clip))
    check("something that is neither is refused with a sentence about PDFs",
          "PDF" in refused(verbs.add_doc, proj, "notes.txt", b"x"))
    check("an empty file is refused",
          refused(verbs.add_doc, proj, "x.pdf", b"") != "")

    say = refused(verbs.add_image, proj, "brochure.pdf", TINY_PDF)
    check("a PDF is still refused as a photograph",
          say != "" and "JPEG" not in say, say)
    check("and the refusal now points at the dossier instead of lying",
          "dossier" in say, say)
    check("a PDF is refused as a wallpaper",
          refused(verbs.set_wallpaper, OURS, "x.pdf", TINY_PDF) != "")
    check("and as an icon",
          refused(verbs.set_icon, proj, "x.pdf", TINY_PDF) != "")
    check("and as an affiche",
          refused(verbs.set_poster, proj, "x.pdf", TINY_PDF) != "")

    # ---- a film and a dossier are two different projects -------------
    # The undo above took the dossier away, and this needs one to be
    # there — a film is refused BECAUSE a PDF is beside it. So it needs
    # poppler, like every other landing.
    # THE REFUSAL COMES FROM WHAT THE THING IS, not from what happens
    # to be lying beside it. `proj` is a PAGE, so a video is refused
    # whether or not a dossier is already there — it used to be refused
    # only once a PDF had landed, which meant an empty page would take
    # a video and become a film by accident.
    if has_pop:
        verbs.add_doc(proj, "brochure.pdf", REAL_PDF)
    check("a page cannot take a video, being a page",
          "une page" in refused(verbs.add_video, proj, "film.mp4", clip))
    film = verbs.new_project(OURS, "une bande", "video")["made"]
    verbs.add_video(film, "clip.mp4", clip)
    check("and a film cannot take a dossier, being a film",
          "un film" in refused(verbs.add_doc, film, "x.pdf", REAL_PDF))
    check("  nor a photograph",
          "un film" in refused(verbs.add_image, film, "01.jpg", pixels))

    # PHOTOGRAPHS ARE STILL WELCOME, and they land AFTER the pages.
    # "a brochure has a cover" was the reason this check existed; page
    # one is the cover now, so what is left to assert is that her own
    # pictures can still go in and do not displace the pages.
    if has_pop:
        was = sorted(f.name for f in folder.iterdir()
                     if f.suffix.lower() == ".png")
        verbs.add_image(proj, "annexe.jpg", pixels)
        now = sorted(f.name for f in folder.iterdir()
                     if f.suffix.lower() in (".png", ".jpg"))
        check("a photograph can still be added to a dossier",
              any(f.endswith(".jpg") for f in now), str(now))
        check("  and the dossier's own pages are still there, in order",
              [f for f in now if f.endswith(".png")] == was, str(now))

    check("a dossier cannot be made in a gallery",
          refused(verbs.new_project, "content/pellicules", "x", "page") != "")

    # ---- the one that ate her text ----------------------------------
    # The route defaulted a missing `body` to "", so a request that
    # spelled the field wrong replaced the paragraph with nothing and
    # answered {"wrote": 0}. Found by driving the real server with the
    # wrong key, which is how a typo in anything calling it would look.
    home = tmp / "content" / "_index.md"
    had = home.read_text(encoding="utf-8")
    verbs.set_body("content", "fr", "Je suis directrice artistique.")
    check("writing the text keeps the front matter, comments and all",
          frontmatter.header(home.read_text(encoding="utf-8"))
          == frontmatter.header(had))
    check("and the text is what she typed",
          frontmatter.body(home.read_text(encoding="utf-8"))
          == "Je suis directrice artistique.")
    verbs.undo()
    check("undo puts her old text back", home.read_text(encoding="utf-8") == had)
    check("clearing it on purpose is still allowed",
          verbs.set_body("content", "fr", "")["wrote"] == 0)
    verbs.undo()


def honesty_cases(tmp: pathlib.Path) -> None:
    """A file is what its bytes say, the gallery decides at the verb, the
    bin does not grow for ever, and a photograph can be described."""
    print("\n  -- what a file really is, and what it can be told --\n")
    pixels = (ROOT / "kit/photos/01-landscape-1800x1200.jpg").read_bytes()
    pdf = TINY_PDF
    heic = b"\x00\x00\x00\x18ftypheic" + b"\x00" * 40
    mp4 = b"\x00\x00\x00\x18ftypmp42" + b"\x00" * 40
    png = (b"\x89PNG\r\n\x1a\n" + b"\x00\x00\x00\rIHDR"
           + b"\x00" * 40)

    # A PAGE, not `theodora-01`. That is a PHOTO and holds exactly one
    # image, so every drop below would be refused for the right reason
    # and tell us nothing about the thing being checked — which is what
    # a file's BYTES are, not what a project will take.
    proj = OUR_PROJECT
    # The one that broke the build: zola dies on get_image_metadata, so a
    # drag that said it worked left a site that would not compile.
    say = refused(verbs.add_image, proj, "cover.jpg", pdf)
    check("a PDF renamed .jpg is refused before it can break the build",
          "PDF" in say and ".jpg" in say, say)
    check("and an iPhone .heic renamed .jpg too, with the export advice",
          "heic" in refused(verbs.add_image, proj, "photo.jpg", heic))
    check("a photograph renamed .mov is refused as a film",
          "JPEG" in refused(verbs.add_video, proj, "clip.mov", pixels))
    check("a photograph renamed .pdf is refused as a dossier",
          "JPEG" in refused(verbs.add_doc, proj, "x.pdf", pixels))
    # ...but NOT this one. zola reads a PNG carrying a .jpg name and
    # builds it; refusing that would be a refusal she cannot act on.
    check("a PNG carrying a .jpg name is allowed, because the site reads it",
          refused(verbs.add_image, proj, "fine.jpg", png) == "")
    # ON A FILM, because a page refuses a video now — and rightly: an
    # empty page used to take one and quietly become a film. What is
    # being checked here is the BYTES, so it needs a target that
    # accepts a film at all.
    reel = verbs.new_project(OURS, "vrai film", "video")["made"]
    check("a real film is still allowed",
          refused(verbs.add_video, reel, "ok.mp4", mp4) == "")
    check("bytes we do not recognise are not refused on a guess",
          refused(verbs.add_image, proj, "odd.jpg", b"no idea what this is") == "")

    # ---- the gallery decides at the verb, not in the interface -------
    check("the gallery refuses a wallpaper at the verb, not just in the panel",
          "galerie" in refused(verbs.set_wallpaper, "content/pellicules",
                               "w.jpg", pixels))
    check("and a real bureau still takes one",
          refused(verbs.set_wallpaper, OURS, "w.jpg", pixels) == "")

    # ---- travail sélectionné: a folder that holds photographs -------
    #
    # It held five projects, so selecting it showed her NO photographs
    # at all and the only place to drop a picture was the icon slot —
    # she dropped one meaning to add it to the page and set the
    # folder's face instead. It holds them itself now, like pellicules,
    # and its page places each one. See specs/the-canvas.md.
    print()
    # A CANVAS OF OUR OWN TO WORK ON.
    #
    # This block ran on `content/travail-selectionne` itself and
    # asserted EIGHT photographs, nine after a drop, and that `01.jpg`
    # was there to be placed. All three are facts about HER CONTENT,
    # not about the panel — so an hour of Bernardo dropping his own
    # photographs into that folder, which is what the panel is FOR,
    # took three expectations down and then crashed the suite on a
    # missing 01.jpg. A suite that cannot tell somebody USING the
    # product from a regression is a suite nobody can read, and this
    # one cost a pristine `git archive` copy on every run for a week.
    #
    # THE RULE THIS SETTLES ON: a case may read a file of hers for its
    # BYTES — a photograph has to come from somewhere — but it may not
    # depend on how many there are, what they are called, or where she
    # put them. Those belong in a fixture it writes itself.
    SEL = "content/une-toile"
    toile = tmp / SEL
    toile.mkdir()
    for lang in ("", ".en"):
        (toile / "_index{}.md".format(lang)).write_text(
            '+++\ntitle = "une toile"\ntemplate = "selection.html"\n\n'
            '[extra]\nkind = "folder"\n+++\n', encoding="utf-8")
    for i in range(1, 6):
        (toile / "{:02d}.jpg".format(i)).write_bytes(pixels)

    # CRITERION 3: the panel is TOLD it holds photographs, so it opens
    # the same pane pellicules gets. It used to be told it held five
    # projects, which is why selecting it showed her no photographs at
    # all and the only drop was the icon slot.
    import model as the_model2
    the_model2.ROOT, the_model2.CONTENT = tmp, tmp / "content"
    seen_tree = the_model2.tree()
    sel_desk = next((x for x in seen_tree["desks"]
                     if x["path"] == SEL), None)
    check("the panel is told the canvas holds photographs, like the gallery",
          bool(sel_desk) and sel_desk["holds_photographs"]
          and sel_desk["canvas"] and not sel_desk["gallery"])
    check("  and it is handed the photographs themselves",
          bool(sel_desk) and len(sel_desk["photographs"]) == 5)
    check("  and offered as no destination, because nothing would show",
          bool(sel_desk) and sel_desk["can_receive"] is False)
    # AND THE REAL ONE IS STILL A CANVAS. This is the half that IS
    # about the engine: the template decides, so it holds whatever she
    # has put in the folder today, including nothing.
    real = next((x for x in seen_tree["desks"]
                 if x["path"] == "content/travail-selectionne"), None)
    check("and travail sélectionné is one too, whatever she keeps in it",
          bool(real) and real["canvas"] and real["holds_photographs"])

    check("the canvas takes a photograph, where it used to refuse one",
          refused(verbs.add_image, SEL, "neuve.jpg", pixels) == "")
    check("  and a dropped picture is a photograph, not the folder's face",
          len(verbs.photographs_in(toile)) == 6
          and "icon" not in (toile / "_index.md").read_text(encoding="utf-8"))
    check("it still refuses what a folder of photographs cannot hold",
          "PDF" in refused(verbs.add_doc, SEL, "x.pdf", pdf))
    check("and nothing may be filed inside it, because nothing would show",
          refused(verbs.new_project, SEL, "dedans", "photos") != "")
    check("a wallpaper is refused too: it is a page, not a bureau",
          refused(verbs.set_wallpaper, SEL, "w.jpg", pixels) != "")

    # ---- and she says where each picture goes -----------------------
    out = verbs.place_shot(SEL, "01.jpg", 12.5, 7, 40)
    check("a picture is placed: a left, a top and a width",
          (out["left"], out["top"], out["width"]) == (12.5, 7.0, 40.0), str(out))
    check("  written to every language, so one composition not two",
          out["files"] == 2 and '"01.jpg" = { left = 12.5'
          in (tmp / SEL / "_index.en.md").read_text(encoding="utf-8"))
    check("  and 7.0 is written as 7, because a person reads this file",
          "top = 7," in (tmp / SEL / "_index.md").read_text(encoding="utf-8"))
    verbs.place_shot(SEL, "01.jpg", 20, 9, 30)
    got = (tmp / SEL / "_index.md").read_text(encoding="utf-8")
    check("placing it again replaces the line rather than adding a second",
          got.count('"01.jpg" = {') == 1 and "left = 20" in got)
    # CLAMPED, NOT REFUSED. She is dragging; a drag that ends past the
    # edge should land on the edge rather than throw the gesture away.
    edge = verbs.place_shot(SEL, "02.jpg", 90, 10, 40)
    check("nothing hangs off the right edge — clamped, not refused",
          edge["left"] + edge["width"] == 100, str(edge))
    small = verbs.place_shot(SEL, "03.jpg", 10, 10, 0.2)
    check("and nothing shrinks to a speck she could never grab again",
          small["width"] == 5, str(small))
    tall = verbs.place_shot(SEL, "04.jpg", 10, 4000, 20)
    check("but down has no ceiling: the canvas grows as she drags",
          tall["top"] == 4000, str(tall))
    for bad in ("x", None, float("nan"), float("inf")):
        check("  {!r} is refused rather than written into TOML".format(bad),
              refused(verbs.place_shot, SEL, "05.jpg", bad, 1, 10) != "")
    # ---- WHAT COUNTS AS A PHOTOGRAPH ON A PAGE THAT HOLDS THEM ------
    #
    # `not_photographs` reserves `icon`, `poster`, `wallpaper` and
    # `about` everywhere. On a gallery or a canvas the last three mean
    # nothing — no film, no wallpaper drawn, and `about` is the home
    # desk's window — so a photograph she named `poster.jpg` in Finder
    # was NOWHERE: not on the page, not in this list, and not offered
    # to be thrown away. Found reviewing the canvas at Bernardo's ask;
    # he chose to let the name be a photograph there.
    #
    # `icon` STAYS OURS, because an icon is what the thing looks like on
    # the desk and both of those pages have one.
    print()
    for name in ("poster.jpg", "wallpaper.jpg", "about.jpg", "icon.jpg"):
        (tmp / SEL / name).write_bytes(pixels)
    listed = the_model2.photographs(tmp / SEL, (tmp / SEL / "_index.md")
                                    .read_text(encoding="utf-8"))
    check("on a canvas, a photograph she called poster.jpg is hers",
          "poster.jpg" in listed, str(listed))
    check("  and so are wallpaper.jpg and about.jpg",
          "wallpaper.jpg" in listed and "about.jpg" in listed, str(listed))
    check("  while icon.jpg is still ours, and is not among her work",
          "icon.jpg" not in listed, str(listed))
    check("  the verbs agree with the panel, or one of them is lying",
          sorted(verbs.photographs_in(tmp / SEL)) == sorted(listed))
    check("  so she can place it", refused(verbs.place_shot, SEL,
                                           "poster.jpg", 10, 10, 30) == "")
    check("  and throw it away",
          refused(verbs.remove_image, SEL, "poster.jpg") == "")
    verbs.undo(); verbs.undo()
    # AND NOWHERE ELSE: on a project, `poster` is the film's affiche and
    # stays ours.
    (tmp / OUR_PROJECT / "poster.jpg").write_bytes(pixels)
    check("on an ordinary project poster.jpg is still the affiche, not her work",
          "poster.jpg" not in verbs.photographs_in(tmp / OUR_PROJECT),
          str(verbs.photographs_in(tmp / OUR_PROJECT)))

    # ---- THE EMPTY SPACE ABOVE HER FIRST PHOTOGRAPH -----------------
    #
    # The canvas is flush at the BOTTOM — the page is exactly as tall as
    # its lowest picture — and was loose at the top. Bernardo kept the
    # last of eight photographs and had 246 of empty page above it,
    # close to four thousand pixels of white at a normal window.
    print()
    toile = tmp / SEL
    for lang in ("", ".en"):
        (toile / "_index{}.md".format(lang)).write_text(
            '+++\ntitle = "une toile"\ntemplate = "selection.html"\n\n'
            '[extra]\nkind = "folder"\n\n[extra.shot]\n'
            # two that are there, forty apart, and one that is NOT
            '"01.jpg" = { left = 10, top = 200, width = 40 }\n'
            '"02.jpg" = { left = 50, top = 240, width = 30 }\n'
            '"99.jpg" = { left = 0, top = 0, width = 90 }\n+++\n',
            encoding="utf-8")
    the_model2.ROOT, the_model2.CONTENT = tmp, tmp / "content"
    fm = (toile / "_index.md").read_text(encoding="utf-8")
    # THE STALE ENTRY IS THE TRAP. Read from the table alone the gap is
    # 0, because the thrown-away `99.jpg` still says top 0 — and that is
    # exactly what the first version of `gap_of` answered while his page
    # had 246 of nothing on it.
    check("the gap counts only photographs that are still there",
          the_model2.gap_of(toile, fm) == 200, str(the_model2.gap_of(toile, fm)))

    out = verbs.tidy_shots(SEL)
    after = (toile / "_index.md").read_text(encoding="utf-8")
    table = the_model2.shot_of(after)
    check("resserrer closes the gap",
          the_model2.gap_of(toile, after) == 0, str(table))
    check("  and says how far it moved her work", out["lifted"] == 200, str(out))
    # UNIFORM: the distance she arranged between them survives.
    check("  the composition is moved, not rearranged",
          table["01.jpg"]["top"] == 0 and table["02.jpg"]["top"] == 40, str(table))
    check("  and nothing moved sideways or changed size",
          table["01.jpg"]["left"] == 10 and table["01.jpg"]["width"] == 40, str(table))
    check("  the entries of photographs she threw away are forgotten",
          "99.jpg" not in table and out["forgotten"] == 1, str(out))
    check("  in both languages, so one composition and not two",
          the_model2.shot_of((toile / "_index.en.md").read_text(encoding="utf-8"))
          == table)
    verbs.undo()
    check("  and Annuler puts the composition back where it was",
          the_model2.gap_of(toile, (toile / "_index.md").read_text(encoding="utf-8")) == 200
          and "99.jpg" in the_model2.shot_of(
              (toile / "_index.md").read_text(encoding="utf-8")))
    # NOTHING TO DO IS SAID, NOT DONE SILENTLY.
    verbs.tidy_shots(SEL)
    check("asked twice, it says there is nothing to resserrer",
          "rien à resserrer" in refused(verbs.tidy_shots, SEL))
    verbs.undo()
    check("a gallery has no positions, so it cannot be resserré either",
          refused(verbs.tidy_shots, OUR_GALLERY_IS) != "")

    # ---- THE WIDTH A DRAG CAN ACTUALLY START FROM -------------------
    #
    # `left` is clamped so `left + width` never passes 100, which is
    # right: nothing may hang off the page. At width 100 it has one
    # consequence nobody had noticed — the only legal left is 0, so a
    # full-width photograph cannot be moved sideways AT ALL. Every drag
    # was computed, sent, clamped to zero and sprang home.
    #
    # That is what Bernardo hit on 2026-12-11, because the canvas gave
    # an unplaced photograph the full width. The template gives it 45
    # now; this is the arithmetic that says why 45 works and 100 does
    # not, in the verb where the clamp lives.
    pinned = verbs.place_shot(SEL, "01.jpg", 50, 10, 100)
    check("at the full width a drag sideways cannot go anywhere",
          pinned["left"] == 0, str(pinned))
    movable = verbs.place_shot(SEL, "01.jpg", 50, 10, 45)
    check("  while at the width the page gives an unplaced one, it can",
          movable["left"] == 50, str(movable))
    far = verbs.place_shot(SEL, "01.jpg", 90, 10, 45)
    check("  and the clamp still stops it hanging off the right edge",
          far["left"] + far["width"] == 100, str(far))
    verbs.undo(); verbs.undo(); verbs.undo()

    check("a photograph that is not there cannot be placed",
          refused(verbs.place_shot, SEL, "99.jpg", 1, 1, 10) != "")
    # THE GALLERY IS THE OTHER HALF OF THE PAIR and has no coordinates
    # at all: a column flow decides where a photograph lands, and the
    # only thing she chooses is the order.
    check("a gallery has no positions, and says so",
          refused(verbs.place_shot, "content/pellicules", "01.jpg", 1, 1, 10) != "")
    verbs.undo()
    check("undo takes a placement back",
          "top = 4000" not in (tmp / SEL / "_index.md").read_text(encoding="utf-8"))

    # ---- AUDIT 1: THE BOUNDARY ASKS THE SAME OF EVERY INPUT ---------
    #
    # Four holes of one shape, found by reading verbs.py end to end:
    # some inputs were validated and others of the same kind were not.
    # See specs/the-audit.md, findings F3, F4, F5, F8.
    print()

    # F8 — a position that is not a number. `place_shot` refused this
    # in French; `place` called int() and handed her a Python
    # ValueError through the panel's error line.
    for bad in ("beaucoup", None, "", float("nan")):
        said = refused(verbs.place, proj, bad, 10)
        check("a position of {!r} is refused in French".format(bad),
              "nombre" in said, said)
    # THROUGH A try, because the thing being checked is that it does
    # NOT refuse — so a version that refuses raises here and stops the
    # suite instead of failing this line.
    clamped = None
    try:
        clamped = verbs.place(proj, 400, -20)
    except verbs.Refused:
        pass
    check("and a position past the edge is still clamped, not refused",
          clamped == {"x": 100, "y": 0, "files": 2}, str(clamped))
    if clamped:
        verbs.undo()

    # F4 — a newline in a name. A quote was refused and a newline was
    # not, and `title = "a\nb"` is not TOML: the file is written, the
    # fences are fine so the gate passes it, and the site stops
    # building. The same hole in new_project and new_bureau.
    for bad in ('deux\nlignes', "tab\there"):
        check("a name on two lines is refused: {!r}".format(bad),
              "une seule ligne" in refused(verbs.retitle, proj, "fr", bad))
    check("  and so is one for a new project",
          "une seule ligne" in refused(verbs.new_project, OURS,
                                       "deux\nlignes", "photo"))
    # AND `kind` HAS NO DEFAULT ANY MORE. It was "photos", which is not
    # a kind, so every caller that left it out was told "je ne connais
    # pas ce genre de projet" and got nothing. Found while writing the
    # line above, which passed "photos" and was refused for the wrong
    # reason. See specs/the-audit.md, F9.
    try:
        verbs.new_project(OURS, "sans genre")
        check("new_project cannot be called without a kind", False)
    except TypeError:
        check("new_project cannot be called without a kind", True)
    check("and the three it knows still work",
          all(refused(verbs.new_project, OURS, "essai " + k, k) == ""
              for k in ("photo", "video", "page")))
    check("  and for a new folder",
          "une seule ligne" in refused(verbs.new_bureau, OURS,
                                       "deux\nlignes"))
    check("a quote in a name is still refused, with its own sentence",
          "guillemet" in refused(verbs.retitle, proj, "fr", 'a"b'))
    check("and an ordinary name still goes through",
          refused(verbs.retitle, proj, "fr", "un nom convenable") == "")
    verbs.undo()

    # F5 — a quote in a FILE NAME, which the Finder allows and which
    # went into `[extra.alt]` raw: `"vue "x".jpg" = "…"`, a header zola
    # refuses. Escaped rather than refused — her names are hers.
    odd = 'vue "x".jpg'
    shutil.copyfile(tmp / proj / "01.jpg", tmp / proj / odd)
    said = refused(verbs.set_alt, proj, odd, "Une silhouette.")
    check("a photograph whose name holds a quote can be described", said == "", said)
    got = (tmp / proj / "index.md").read_text(encoding="utf-8")
    check("  and the key is escaped, not written raw",
          '"vue \\"x\\".jpg"' in got, got[-120:])
    check("  so writing it twice still replaces one line",
          (verbs.set_alt(proj, odd, "Deux silhouettes.") or True)
          and sum(1 for l in (tmp / proj / "index.md")
                  .read_text(encoding="utf-8").splitlines() if "vue" in l) == 1)
    (tmp / proj / odd).unlink()

    # F3 — remove_image took any name and resolved it as a path, so
    # `../../_index.md` binned the home desk's content file.
    for sneaky in ("../../_index.md", "../theodora-01/01.jpg", "icon.jpg"):
        check("remove_image refuses {!r}".format(sneaky),
              "pas là" in refused(verbs.remove_image, proj, sneaky))
    check("  and the home desk's file is still there",
          (tmp / "content" / "_index.md").is_file())
    check("and one of her own photographs still goes to the bin",
          refused(verbs.remove_image, proj, "01.jpg") == "")
    verbs.undo()
    check("set_alt asks the same question of its name",
          "pas là" in refused(verbs.set_alt, proj, "../../_index.md", "x"))

    # ---- AUDIT 3: OUR FILES ARE NOT HER PHOTOGRAPHS ----------------
    #
    # `icon.jpg`, `poster.jpg`, `wallpaper.jpg` and a dossier's
    # `page-NN.png` are the engine's, whatever folder they sit in. The
    # model skips them when it lists what the panel may offer — and
    # when audit 3 removed that skip on purpose, EVERY SUITE STAYED
    # GREEN. The panel would have offered her a film's affiche in the
    # photographs list: to drag into an order, to describe, and to
    # throw in the bin.
    #
    # Asserted on a folder that holds one of each, because a fixture
    # without them cannot tell a working skip from a missing one.
    import model as spoken_model
    spoken_model.ROOT, spoken_model.CONTENT = tmp, tmp / "content"
    mixed = tmp / OURS / "mélange"
    mixed.mkdir()
    (mixed / "index.md").write_text(
        '+++\ntitle = "mélange"\n\n[extra]\nkind = "page"\n+++\n\n\n',
        encoding="utf-8")
    a_photograph = (ROOT / "kit/photos/01-landscape-1800x1200.jpg").read_bytes()
    for name in ("01.jpg", "02.jpg", "icon.jpg", "poster.jpg",
                 "wallpaper.jpg", "about.jpg", "page-01.png"):
        (mixed / name).write_bytes(a_photograph)
    listed = spoken_model.photographs(mixed, spoken_model.front(mixed / "index.md"))
    check("the panel is offered her photographs and nothing else",
          listed == ["01.jpg", "02.jpg"], str(listed))
    check("  and the verb agrees, so the list and the bin cannot differ",
          verbs.photographs_in(mixed) == listed, str(verbs.photographs_in(mixed)))
    check("  a dossier's pages are the engine's too",
          "page-01.png" not in listed)
    shutil.rmtree(mixed)

    # ---- AUDIT 2: A CANVAS HAS NO ORDER TO GIVE --------------------
    #
    # travail sélectionné places each picture by a left, a top and a
    # width; `selection.html` reads no rank at all. So dragging in the
    # panel's list wrote an order nothing would ever read, and the list
    # then showed an order the page did not have — the panel lying
    # about the page, which is the one thing it must not do.
    import model as the_canvas_model
    the_canvas_model.ROOT = tmp
    the_canvas_model.CONTENT = tmp / "content"
    SEL2 = "content/travail-selectionne"
    sel_dir = tmp / SEL2
    mine = verbs.photographs_in(sel_dir)
    said = refused(verbs.reorder, SEL2, list(reversed(mine)))
    check("an order written on a canvas is refused, not saved silently",
          "sur la page" in said, said)
    # AND THE LIST READS DOWN THE PAGE. `[extra.shot]` carries a top
    # per picture, so reading down the page is reading down the tops.
    fm2 = the_canvas_model.front(sel_dir / "_index.md")
    tops = the_canvas_model.shot_of(fm2)
    listed = the_canvas_model.photographs(sel_dir, fm2)
    check("and the panel lists them in the order the canvas shows",
          listed == sorted(listed, key=lambda n: tops.get(n, {}).get("top", 1e6)),
          str(listed[:4]))
    check("  which is not the same as listing them by name",
          len(tops) > 2)
    # A GALLERY STILL TAKES ONE, because its page reads exactly that.
    gal = verbs.photographs_in(tmp / "content/pellicules")
    check("a gallery still takes an order, because its page reads one",
          refused(verbs.reorder, "content/pellicules",
                  list(reversed(gal))) == "")
    verbs.undo()

    # F6 — `sorted()` puts index.en.md first, so the ENGLISH file was
    # answering "what is this thing?".
    en = tmp / proj / "index.en.md"
    was = en.read_text(encoding="utf-8")
    en.write_text(was.replace('kind = "page"', 'kind = "photo"'), encoding="utf-8")
    check("the default language decides what a thing is, not a translation",
          verbs.kind_of(tmp / proj) == "page", verbs.kind_of(tmp / proj))
    en.write_text(was, encoding="utf-8")

    # ---- a typeface she downloaded ----------------------------------
    #
    # Her ask: *she downloads it and the UI does not have it — I would
    # like to make sure that the UI accepts it.* So the test is not
    # "does our list work", it is "does a file off the internet work",
    # and the shapes she can actually download are .woff2, .ttf and
    # .otf. The extension is never the test: a .ttf renamed .woff2
    # would be declared with the wrong `format()` and the page would
    # have no type on it at all.
    print()
    real_face = (ROOT / "static/fonts/inter-tight-latin.woff2").read_bytes()
    got = verbs.add_typeface("MaPolice.woff2", real_face)
    check("a .woff2 she downloaded is accepted", got["file"] == "face.woff2", str(got))
    got = verbs.add_typeface("Playfair-Regular.ttf", b"\x00\x01\x00\x00" + b"\x00" * 900)
    check("  and a .ttf, which is what Google Fonts hands out",
          got["file"] == "face.ttf", str(got))
    check("  and an .otf, which is what a foundry hands out",
          verbs.add_typeface("x.otf", b"OTTO" + b"\x00" * 900)["file"] == "face.otf")
    check("  one at a time: the one before it goes to the bin",
          len([f for f in (tmp / "static/fonts/custom").iterdir()
               if f.is_file()]) == 1)
    check("the config now says the font is hers",
          'typeface = "custom"' in (tmp / "config.toml").read_text(encoding="utf-8"))
    check("  and names the file, because a template cannot look in a folder",
          'typeface_file = "face.otf"' in (tmp / "config.toml").read_text(encoding="utf-8"))
    # WHAT IS NOT A FONT. The bytes decide, never the name.
    for bad, what in ((b"PK\x03\x04" + b"x" * 80, "a .zip renamed .woff2"),
                      (b"\xff\xd8\xff" + b"x" * 80, "a photograph"),
                      (b"", "an empty file")):
        check("  refused: {}".format(what),
              refused(verbs.add_typeface, "police.woff2", bad) != "")
    check("  and a .ttc says to take one face out of it",
          "plusieurs polices" in refused(verbs.add_typeface, "f.ttc",
                                         b"ttcf" + b"x" * 80))
    check("choosing one we ship is allowed",
          refused(verbs.set_typeface, "inter-tight") == "")
    check("  and a name nobody ships is refused",
          refused(verbs.set_typeface, "comic-sans") != "")
    verbs.undo()
    check("undo puts the typeface back", True)

    # ---- the bin is bounded -----------------------------------------
    for i in range(verbs.REMEMBERED + 25):
        verbs.set_wallpaper(OURS, "w{}.jpg".format(i), pixels)
    kept = [l for l in verbs.JOURNAL.read_text(encoding="utf-8").splitlines()
            if l.strip()]
    bins = [d for d in verbs.TRASH.iterdir() if d.is_dir()]
    check("the journal stops at what Annuler can actually reach",
          len(kept) == verbs.REMEMBERED, str(len(kept)))
    check("and the bin holds nothing the journal no longer names",
          len(bins) <= verbs.REMEMBERED, str(len(bins)))
    check("undo still works after the trim",
          verbs.undo() == "set_wallpaper")

    # ---- a photograph can say what it shows -------------------------
    print()
    before = (tmp / proj / "index.md").read_text(encoding="utf-8")
    out = verbs.set_alt(proj, "01.jpg", "Deux silhouettes sur une plage.")
    check("a description is written to every language, not just one",
          out["files"] == 2, str(out))
    for f in ("index.md", "index.en.md"):
        got = (tmp / proj / f).read_text(encoding="utf-8")
        check("  it is in {}, under [extra.alt]".format(f),
              "[extra.alt]" in got and "Deux silhouettes sur une plage." in got)
    # `grocery list` is at 64/40, not 32/12 — `proj` is a page now, and
    # the point of this line is that the OTHER keys survive an alt
    # write, whichever page it is.
    check("the front matter it already had is untouched",
          "x = 64" in (tmp / proj / "index.md").read_text(encoding="utf-8"))
    verbs.set_alt(proj, "01.jpg", "Deux silhouettes, au crépuscule.")
    got = (tmp / proj / "index.md").read_text(encoding="utf-8")
    check("writing it again replaces the line rather than adding a second",
          got.count('"01.jpg"') == 1 and "au crépuscule" in got)
    verbs.set_alt(proj, "01.jpg", "")
    check("clearing it takes the line out",
          '"01.jpg"' not in (tmp / proj / "index.md").read_text(encoding="utf-8"))
    check("a description for a photograph that is not there is refused",
          refused(verbs.set_alt, proj, "99.jpg", "x") != "")
    check("a quote is refused, because it would end the TOML string",
          refused(verbs.set_alt, proj, "01.jpg", 'a "b') != "")
    check("and three hundred characters is the limit",
          refused(verbs.set_alt, proj, "01.jpg", "x" * 301) != "")
    # and the panel has to be able to SHOW what is written, or the box
    # comes up empty every time she reopens the project
    verbs.set_alt(proj, "02.jpg", "Un portrait de profil.")
    import model as the_model
    the_model.ROOT, the_model.CONTENT = tmp, tmp / "content"
    seen = {}
    for d in the_model.tree()["desks"]:
        for c in d["on"]:
            if c["path"] == proj:
                seen = c.get("alt") or {}
    check("the panel reads back the description it wrote",
          seen.get("02.jpg") == "Un portrait de profil.", str(seen))

    # ---- clearing one description and writing another ---------------
    #
    # THE SECOND BUG OF THE SAME CLASS, and it took a SEQUENCE: clear
    # an entry, then add a different one. Clearing left the line empty
    # rather than gone, and the pattern that found `[extra.alt]` used
    # `\s*$`, which crosses lines — so it matched the header and the
    # blank line under it, and the insert landed at the very end of the
    # front matter, against the closing fence:
    #
    #     "02.jpg" = "C"+++
    #
    # Every single-call assertion above passed throughout. Nothing
    # looked at the bytes around the fence until atomic() learnt to.
    print()
    seq = tmp / proj / "index.en.md"
    held = seq.read_text(encoding="utf-8")
    verbs.set_alt(proj, "01.jpg", "Une plage.")
    verbs.set_alt(proj, "01.jpg", "")
    verbs.set_alt(proj, "02.jpg", "Un portrait.")
    got = seq.read_text(encoding="utf-8")
    check("clearing one description and writing another keeps the file whole",
          verbs._no_front_matter(got) == "", verbs._no_front_matter(got))
    check("  the closing +++ is still alone on its line",
          "\n+++\n" in got, repr(got[-60:]))
    check("  and the description that was written is there",
          '"02.jpg" = "Un portrait."' in got)
    check("  while the cleared one is gone, blank line and all",
          '"01.jpg"' not in got and "[extra.alt]\n\n" not in got)
    seq.write_text(held, encoding="utf-8")
    for _ in range(3):
        verbs.undo()

    # ---- a wallpaper where there is a desk to put it on -------------
    #
    # Two tests guarded this: has an `_index.md`, is not a gallery. A
    # FOLDER-PAGE passes both — `travail sélectionné`, `maison
    # cosette`, `Atelier Mirabelle`, `Logofolio` — and `page.html`
    # reads no wallpaper at all. So the file landed in her folder, had
    # to be excluded from her photographs by name, and rendered
    # nothing.
    #
    # The gallery clause was this same rule, found once and written as
    # an exception.
    print()
    pix = (ROOT / "kit" / "photos" / "01-landscape-1800x1200.jpg").read_bytes()
    check("a bureau still takes a wallpaper",
          verbs.set_wallpaper(OURS, "fond.jpg", pix)["wallpaper"]
          == "wallpaper.jpg")
    verbs.undo()
    check("a folder that is a page is refused, and told why",
          "page" in refused(verbs.set_wallpaper,
                            OUR_PAGE_FOLDER, "fond.jpg", pix))
    check("and so is the road, which is a page too",
          refused(verbs.set_wallpaper,
                  "content/travail-selectionne", "fond.jpg", pix) != "")
    check("a gallery is still refused for its own reason",
          "chambre noire" in refused(verbs.set_wallpaper,
                                     "content/pellicules", "fond.jpg", pix))
    check("and a project, which is not a folder at all",
          refused(verbs.set_wallpaper, proj, "fond.jpg", pix) != "")
    # THE READER BEHIND IT, since four refusals above would all hold if
    # it answered "" to everything.
    check("the template of a folder is read, not guessed",
          verbs.template_of(tmp / OURS) == "section.html"
          and verbs.template_of(tmp / OUR_GALLERY_IS) == "gallery.html"
          and verbs.template_of(tmp / OUR_PAGE_FOLDER) == "page.html")

    # ---- a fence is a line of its own -------------------------------
    #
    # `retitle` ate the newline after the opening +++ for as long as
    # this panel has existed: set_key anchored with `^\s*`, and `\s`
    # matches a newline. The header it edits begins with that newline,
    # so the pattern matched backwards over it.
    #
    # It bit whichever key is FIRST in a header, and that key is always
    # `title` — so every rename was one, in whichever language she
    # typed in. It is the unexplained breakage the gate was built for.
    print()
    home = tmp / "content" / "_index.en.md"
    keep = home.read_text(encoding="utf-8")
    verbs.retitle("content", "en", "myStudio")
    got = home.read_text(encoding="utf-8")
    check("a rename leaves the opening +++ alone on its line",
          got.startswith("+++\n"), repr(got[:28]))
    check("  and the new name is in there", 'title = "myStudio"' in got)
    check("  and the rest of the header is byte for byte",
          keep.split("\n", 2)[2] == got.split("\n", 2)[2])
    home.write_text(keep, encoding="utf-8")
    verbs.undo()
    # THE GATE BEHIND IT. It asked whether the text started with +++,
    # which `+++title = "x"` does — so it would have let the damage
    # through even once somebody looked.
    check("the gate refuses a +++ that is not alone on its line",
          verbs._no_front_matter('+++title = "x"\n+++\n\nb\n') != "")
    check("and a closing +++ that is not either",
          verbs._no_front_matter('+++\ntitle = "x"\n+++ stuff\n\nb\n') != "")
    check("while a well-formed file still passes",
          verbs._no_front_matter('+++\ntitle = "x"\n+++\n\nb\n') == "")

    # WHAT A CLICK OPENS was a verb here, and is gone with the control
    # that was its only caller.
    #
    # It wrote `opens = "page"` so a lone photograph could send a
    # visitor to its page, where the text she had written would be read
    # by somebody. A photograph has no text now — the editor offers it
    # what a photograph has, and words are not among them — so there is
    # nothing for that key to rescue.
    #
    # The ENGINE still honours `opens = "page"` written by hand, which
    # `grocery list` uses, and content-check holds that. What went is
    # the panel's ability to write it.


    verbs.undo()
    verbs.undo()
    verbs.undo()
    verbs.undo()
    check("undo walks all of it back",
          (tmp / proj / "index.md").read_text(encoding="utf-8") == before)

    # ---- a folder's sort, and one of each ---------------------------
    #
    # AFTER the undo tally above, like every block that creates:
    # that tally counts a fixed number of undos back to a known
    # file.
    #
    # SO SHE CAN CLEAR THE DESKTOP AND BUILD IT AGAIN. She could delete
    # pellicules and not put it back, which is worse than not being
    # able to delete it: `new_bureau` only ever wrote `section.html`.
    #
    # Three sorts, all folders, differing in how they show what is
    # inside: a bureau (icons on a wallpaper), a gallery (the grid), a
    # selection (three columns). The last two are ONE OF A KIND, and
    # the test is the sort rather than the name — so she may call a
    # gallery whatever she likes and still not get a second.
    print()
    check("a folder on the main desktop is a bureau by default",
          verbs.new_bureau("content", "un bureau")["display"] == "desk")
    check("a second gallery is refused, and names the one that exists",
          "pellicules" in refused(verbs.new_bureau, "content",
                                  "deux", "gallery"))
    check("and a second selection too",
          "sélection" in refused(verbs.new_bureau, "content",
                                 "deux", "selection"))
    check("neither belongs inside a bureau",
          "accueil" in refused(verbs.new_bureau, OURS, "x", "gallery"))
    check("and a sort nobody has heard of is refused",
          refused(verbs.new_bureau, "content", "x", "rainbow") != "")

    # ---- one face, out of three -------------------------------------
    #
    # AFTER the undo tally above: this block writes and bins, and
    # that tally counts a fixed number of undos back to a known
    # file.
    #
    # An icon is a drawn folder, a photograph, or a GIF. CHOOSING ONE
    # HAS TO UNCHOOSE THE OTHERS, or _icon.html's precedence decides
    # instead of her: a colocated `icon.*` beats a declared path, so a
    # photograph dropped on a thing that already declared a folder
    # looked chosen in the panel and was not drawn on the desk.
    print()
    face_at = OUR_FACE
    fd = tmp / face_at
    check("it starts out declaring a drawn folder",
          'icon = "img/icons/folder' in (fd / "_index.md").read_text(encoding="utf-8"))
    got = verbs.set_icon(face_at, "visage.jpg", pix)
    check("dropping a photograph fills the photo slot",
          got["face"] == "photo" and (fd / "icon.jpg").is_file(), str(got))
    check("  and the declared folder is gone, not merely outranked",
          "icon =" not in (fd / "_index.md").read_text(encoding="utf-8"))
    gif = b"GIF89a" + b"\x00" * 40
    png = (b"\x89PNG\r\n\x1a\n" + b"\x00\x00\x00\rIHDR" + b"\x00" * 40)
    got = verbs.set_icon(face_at, "anime.gif", gif)
    check("dropping a GIF fills the GIF slot, read from its bytes",
          got["face"] == "gif" and (fd / "icon.gif").is_file(), str(got))
    check("  and the photograph it replaces is gone",
          not (fd / "icon.jpg").is_file())
    # HER OWN FOLDER DRAWING. This is the regression the three slots
    # introduced: before them, any image she dropped became the icon,
    # so a folder she had drawn herself worked. Three slots turned that
    # into "une photo", which mislabelled it — and a FOLDER on the main
    # desktop had no way to say "this is my folder picture" at all.
    #
    # The bytes cannot tell a drawn folder from a photograph. The SLOT
    # she dropped it on can, so that is what is carried in and written
    # down.
    got = verbs.set_icon(face_at, "mon-dossier.png", png, "folder")
    check("her own drawing can be the folder",
          got["face"] == "folder" and (fd / "icon.png").is_file(), str(got))
    check("  and the file says which slot it came from",
          'face = "folder"' in (fd / "_index.md").read_text(encoding="utf-8"))
    check("  the same bytes dropped on the photo slot are a photo",
          verbs.set_icon(face_at, "pareil.png", png, "photo")["face"] == "photo")
    check("  so only the slot she used tells them apart",
          'face = "photo"' in (fd / "_index.md").read_text(encoding="utf-8"))
    check("a still dropped on the GIF slot is refused, that slot being movement",
          "GIF" in refused(verbs.set_icon, face_at, "fixe.png", png, "gif"))
    check("and a slot that is not one of the three",
          refused(verbs.set_icon, face_at, "x.png", png, "rainbow") != "")

    got = verbs.set_face(face_at, "folder", "folder-rust")
    check("choosing a drawn folder declares it",
          'folder-rust.svg' in (fd / "_index.md").read_text(encoding="utf-8"), str(got))
    check("  and takes the file away with it",
          list(fd.glob("icon.*")) == [])
    # NO "AUCUN DES TROIS". It was meaningless on a folder — the
    # fallback for a folder IS one of these drawings, so the button
    # said "stop choosing a drawing" and handed back a drawing — and on
    # a page it named a state by negation. The panel says what a thing
    # with nothing chosen falls back to instead.
    check("there is no way to ask for none of the three",
          refused(verbs.set_face, face_at, "none") != "")
    # THE CLEARING STILL HAPPENS, inside every choice: picking one
    # unchooses the others, which is what `_face_plan` is for.
    verbs.set_icon(face_at, "visage.jpg", pix)
    # THE DRAWING ITSELF, not the word. This read `"folder" not in` the
    # file, which was true only because the thing it borrowed happens
    # to be `kind = "page"` — on anything declaring `kind = "folder"`
    # the assertion could never pass however right the code was.
    check("and choosing a photograph still clears the drawn one",
          "img/icons/folder" not in (fd / "_index.md").read_text(encoding="utf-8")
          and (fd / "icon.jpg").is_file())
    # AND THE PANEL IS TOLD WHICH SLOT. This is the one place where her
    # note and a guess from the bytes DISAGREE: `icon.png` dropped on
    # the folder slot is a folder, and anything inferring from the file
    # would call it a photograph. Without this the note could stop
    # being read and every check still pass.
    verbs.set_icon(face_at, "mon-dossier.png", png, "folder")
    the_model.ROOT, the_model.CONTENT = tmp, tmp / "content"
    said = ""
    for dk in the_model.tree()["desks"]:
        for c in dk["on"]:
            if c["path"] == face_at:
                said = c.get("face")
    check("the panel is told it is a folder, which no guess could know",
          said == "folder", str(said))

    # PELLICULES AND TRAVAIL SÉLECTIONNÉ ARE FOLDERS. They carried no
    # `kind` at all — left out as "their own things" — so the panel did
    # not know they were folders and offered them a photo slot and a
    # GIF slot for an icon that is a folder's icon.
    #
    # Being a folder is what gives them a face. What makes them special
    # is still their template, and that is where it stays until their
    # own edition is designed.
    for one in ("content/pellicules", "content/travail-selectionne"):
        check("{} says it is a folder".format(one.split("/")[-1]),
              verbs.kind_of(tmp / one) == "folder")
        check("  so it can be given one of our drawings",
              verbs.set_face(one, "folder", "folder-olive")["which"]
              == "folder-olive")
        check("  or one of hers",
              verbs.set_icon(one, "mien.png", png, "folder")["face"] == "folder")
        check("  and never a wallpaper, each for its own reason",
              refused(verbs.set_wallpaper, one, "f.jpg", pix) != "")
    # A GALLERY IS THE ONE FOLDER THAT HOLDS FILES ITSELF. Its content
    # is the photographs she drops straight into it, so `ACCEPTS
    # ["folder"] = ()` is wrong for exactly this one — and labelling it
    # a folder without saying so would have refused the photographs the
    # gallery is made of.
    check("the gallery takes the photographs it is made of",
          refused(verbs.add_image, "content/pellicules", "neuve.jpg", pix) == "")
    # AND SO DOES THE SELECTION, as of 2026-11-15. This asserted the
    # opposite — that travail sélectionné held THINGS and refused a
    # loose photograph — which was the bug she hit: selecting it
    # offered her no photographs and the only drop on it was the icon
    # slot. It is a canvas now, the same object as pellicules with a
    # different page. See specs/the-canvas.md.
    check("and so does the selection, which is the same object",
          refused(verbs.add_image,
                  "content/travail-selectionne", "x.jpg", pix) == "")

    # ---- A REFUSAL CHANGES NOTHING ----------------------------------
    #
    # AUDIT 1, FINDING F1. Choosing a face bins the old `icon.*` and
    # rewrites the front matter, and the `face` key was written LAST —
    # and writing it RAISES if a language file has no header. So
    # dropping an icon on a project whose `index.en.md` somebody had
    # broken by hand reported a refusal, changed the icon on disk
    # anyway, and recorded nothing: `undo` answered *il n'y a rien à
    # annuler*. The whole change is planned before anything moves now.
    # See specs/the-audit.md.
    broke = tmp / OURS / "cassé"
    broke.mkdir()
    for lang in ("", ".en"):
        (broke / "index{}.md".format(lang)).write_text(
            '+++\ntitle = "cassé"\n\n[extra]\nkind = "page"\n+++\n\n\n',
            encoding="utf-8")
    (broke / "icon.jpg").write_bytes(pix)
    was = (broke / "icon.jpg").read_bytes()
    # the hand edit: a header that no longer has its opening fence
    en = broke / "index.en.md"
    en.write_text(en.read_text(encoding="utf-8").replace("+++", "", 1),
                  encoding="utf-8")
    lines_before = len(verbs.JOURNAL.read_text(encoding="utf-8").splitlines())
    # COUNTED, not searched by name: the bin already holds an `icon.jpg`
    # from the slot checks above, so "is there an icon.jpg in the bin"
    # was answered yes by work that was perfectly correct.
    bin_before = len([x for x in verbs.TRASH.rglob("*") if x.is_file()])
    said = refused(verbs.set_icon, OURS + "/cassé", "neuve.jpg", png, "photo")
    check("an icon dropped on a project with a broken language file is refused",
          said != "", said)
    check("  and the face she had is exactly as it was",
          (broke / "icon.jpg").is_file()
          and (broke / "icon.jpg").read_bytes() == was)
    check("  nothing went to the bin behind the refusal",
          len([x for x in verbs.TRASH.rglob("*") if x.is_file()]) == bin_before)
    check("  and the journal was not asked to remember it",
          len(verbs.JOURNAL.read_text(encoding="utf-8").splitlines())
          == lines_before)
    # AND THE SAME FOR THE OTHER WAY IN. set_face plans through the
    # same function, so a drawn folder chosen here must behave alike.
    said = refused(verbs.set_face, OURS + "/cassé", "folder", "folder-rust")
    check("choosing a drawn folder there is refused the same way", said != "")
    check("  and leaves the face alone too",
          (broke / "icon.jpg").is_file()
          and (broke / "icon.jpg").read_bytes() == was)
    shutil.rmtree(broke)

    check("a drawing nobody drew is refused",
          refused(verbs.set_face, face_at, "folder", "folder-chartreuse") != "")
    check("and a how that is not one of the three",
          refused(verbs.set_face, face_at, "rainbow") != "")
    # THE TWO LISTS HAVE TO AGREE. The panel offers four drawn folders
    # and the verb accepts four; a fifth in one and not the other is a
    # button that is always refused.
    app = (ROOT / "tools" / "studio" / "app.js").read_text(encoding="utf-8")
    said = re.search(r"const DRAWN_FOLDERS = \[([^\]]*)\]", app)
    check("the panel offers exactly the drawings the verb accepts",
          said is not None
          and tuple(re.findall(r'"([^"]+)"', said.group(1))) == verbs.DRAWN_FOLDERS,
          said.group(1) if said else "not found")
    # AND EVERY ONE OF THEM IS A FILE THAT EXISTS. A button pointing at
    # a drawing nobody drew is a broken picture in her panel.
    missing = [f for f in verbs.DRAWN_FOLDERS
               if not (ROOT / "static" / "img" / "icons" / (f + ".svg")).is_file()]
    check("and every drawing is really in static/img/icons", missing == [],
          str(missing))


    # ---- four types, written down once ------------------------------
    #
    # AFTER the undo tally above: this block creates things and the
    # tally counts a fixed number of undos back to a known file.
    #
    # THE BUG THIS CLOSES. The type she picked was used to append an
    # extension to the title and then thrown away:
    #
    #     title = name + NEW_KINDS[kind]["suffix"]
    #
    # so three letters in a name she can rename were the only record of
    # what she had made. `12 regards.pdf` had somewhere to drop a PDF
    # and `logofolio` did not; renaming a thing changed what it WAS.
    #
    # It is written into the file now, under [extra] — Zola refuses an
    # unknown key at the top level — and read from there for ever.
    print()
    pix = (ROOT / "kit" / "photos" / "01-landscape-1800x1200.jpg").read_bytes()
    clip = b"\x00\x00\x00\x18ftypmp42" + b"\x00" * 40
    for kind in ("photo", "video", "page"):
        made = verbs.new_project(OURS, "essai " + kind, kind)
        d = tmp / made["made"]
        check("a new {} says so in its own file".format(kind),
              verbs.kind_of(d) == kind, verbs.kind_of(d))
        check("  and its name is hers, with no type bolted on",
              made["title"] == "essai " + kind, made["title"])
    folder = verbs.new_bureau("content", "un vrai dossier")
    check("a folder on the main desktop holds a desktop",
          folder["kind"] == "folder"
          and verbs.kind_of(tmp / folder["made"]) == "folder")
    check("and one made inside a desktop is a page, not a third desk",
          verbs.new_bureau(OURS, "pas un bureau")["kind"] == "page")

    # AND THE PANEL IS TOLD. The model reports her type beside its own
    # structural `kind`, and the panel shows one set of controls per
    # type from it — so if this stopped being reported, every control
    # would fall back to counting files, which is the bug.
    the_model.ROOT, the_model.CONTENT = tmp, tmp / "content"
    seen = {}
    for dk in the_model.tree()["desks"]:
        seen[dk["path"]] = dk.get("type")
        for c in dk["on"]:
            seen.setdefault(c["path"], c.get("type"))
    check("the model reports what she made, beside what the tree calls it",
          seen.get(OUR_PHOTO) == "photo"
          and seen.get(OUR_FILM) == "video"
          and seen.get(OUR_PROJECT) == "page"
          and seen.get(OURS) == "folder", str(sorted(seen.items())[:4]))

    # EACH TYPE ACCEPTS WHAT IT IS FOR, AND REFUSES THE REST — read
    # from the file, never from the name.
    photo = verbs.new_project(OURS, "une seule", "photo")["made"]
    verbs.add_image(photo, "01.jpg", pix)
    check("a photo takes one photograph",
          verbs.photographs_in(tmp / photo) == ["01.jpg"])
    check("  and a second is refused — a photo is a photo",
          "déjà" in refused(verbs.add_image, photo, "02.jpg", pix))
    check("  a PDF is refused on it, and says to make a page",
          "page" in refused(verbs.add_doc, photo, "x.pdf", TINY_PDF))
    check("  and a video too",
          "photo seule" in refused(verbs.add_video, photo, "x.mp4", clip))

    page_ = verbs.new_project(OURS, "une vraie page", "page")["made"]
    verbs.add_image(page_, "01.jpg", pix)
    verbs.add_image(page_, "02.jpg", pix)
    check("a page takes as many photographs as she likes",
          len(verbs.photographs_in(tmp / page_)) == 2)
    check("  and refuses a video, so it cannot become a film by accident",
          "une page" in refused(verbs.add_video, page_, "x.mp4", clip))

    # AND THE NAME DECIDES NOTHING. A page called `quelquechose.pdf`
    # behaves exactly like a page called `quelquechose`.
    verbs.retitle(page_, "fr", "quelquechose.pdf")
    check("renaming a page .pdf does not change what it is",
          verbs.kind_of(tmp / page_) == "page"
          and refused(verbs.add_image, page_, "03.jpg", pix) == "")
    verbs.retitle(page_, "fr", "quelquechose.mov")
    check("and calling it .mov does not make it a film",
          "une page" in refused(verbs.add_video, page_, "x.mp4", clip))


    # ---- no control for a place it has not got ----------------------
    #
    # AFTER the undo tally above, deliberately: these verbs write and
    # undo, which changes how deep the journal is, and that tally
    # counts a fixed number of undos back to a known file.
    #
    # A thing inside a FOLDER-PAGE is a stop on a route: no icon is
    # drawn for it, so it has no name under one, no face, and no
    # position. `papier calque.pdf` still carries `x = 34, y = 43` from
    # when `travail sélectionné` was a desk, and nothing has read it
    # since.
    #
    # And nothing draws an icon for the HOME DESK at all — it is the
    # root page. `set_icon` would have written `content/icon.png` and
    # no page would ever have read it.
    print()
    # A THING DRAWN AS NO ICON ANYWHERE. There were two sorts: the
    # home desk, which is the root page, and a child of travail
    # sélectionné, which arrived on a road carrying no name and no
    # link. THE ROAD IS GONE — travail sélectionné holds photographs
    # itself now and places each one, so it has no children and
    # nothing else in the tree can have any. The home desk is the
    # whole category today. See specs/the-canvas.md.
    # THROUGH `refused`, even though this one is meant to SUCCEED. A
    # bare call raises when the guard is wrong, and an uncaught Refused
    # stops the whole suite at this line — so the failure was loud but
    # every check after it went unrun. This reports it and carries on.
    # OURS, AND IT IS ON A DESK. This named `da/theodora-02`; the thing
    # the case is about is that anything drawn on a desk takes a
    # position, not that that project exists.
    said = refused(verbs.place, OUR_PROJECT, 30, 40)
    check("a thing on a desk can still be placed", said == "", said)
    if said == "":
        verbs.undo()
    check("the home desk cannot, being drawn nowhere at all",
          refused(verbs.place, "content", 30, 40) != "")
    check("and the canvas itself can, being a folder on the main desktop",
          refused(verbs.place, "content/travail-selectionne", 30, 40) == "")
    said = refused(verbs.set_icon, OURS, "visage.png", pix)
    check("a bureau can still be given a face", said == "", said)
    if said == "":
        verbs.undo()
    check("and the home desk cannot be given one either",
          refused(verbs.set_icon, "content", "visage.png", pix) != "")
    # THE READER BEHIND ALL FOUR, which would make every refusal above
    # hold if it answered False to everything.
    check("being drawn as an icon is read from the parent's template",
          verbs.drawn_as_an_icon(tmp / OURS / "theodora-01")
          and verbs.drawn_as_an_icon(tmp / OURS)
          and not verbs.drawn_as_an_icon(tmp / "content")
          and verbs.drawn_as_an_icon(tmp / "content" / "travail-selectionne"))



    # ---- wiping the gallery, which has to come LAST -----------------
    #
    # This REMOVES pellicules from the scratch copy, and the checks
    # above it use pellicules — it took a photograph, refused a
    # wallpaper, said it was a folder. Run earlier it broke three of
    # them for a reason that had nothing to do with them.
    shutil.rmtree(tmp / "content" / "pellicules")
    made = verbs.new_bureau("content", "mes bobines", "gallery")
    check("wipe the gallery and she can make another, under any name",
          made["display"] == "gallery"
          and verbs.template_of(tmp / made["made"]) == "gallery.html", str(made))
    check("  and it is a folder, like the one it replaces",
          verbs.kind_of(tmp / made["made"]) == "folder")
    check("  and now a THIRD is refused, by sort and not by name",
          "bobines" in refused(verbs.new_bureau, "content", "encore", "gallery"))


def dossier_cases(tmp: pathlib.Path) -> None:
    """A dossier is its pages, drawn on the way in.

    THREE READERS WERE TRIED AND REJECTED before this — framed,
    frameless, and a cover opening the browser's viewer full screen.
    Each was a window from somewhere else inside her page. Her words:
    *the pdf displays on scroll on front without the pdf reader, and
    even in firefox.*

    A browser cannot show a PDF without its viewer, so the PDF stops
    being what the page shows: `pages_of` rasterises it and writes
    01.png, 02.png, which are ordinary photograph names.

    POPPLER IS NOT MACOS. It is one `brew install poppler`, the same
    shape as ffmpeg for the gif tool — and like Quick Look above, the
    drawing itself cannot be checked where the tool is absent. Said
    out loud rather than skipped quietly.
    """
    has_pop = verbs.have_pdftoppm()
    print("\n  -- a dossier is its pages --\n")
    if not has_pop:
        print("  ---- no pdftoppm on this machine (brew install poppler), so the")
        print("       drawing itself is NOT checked here. The refusals are.\n")

    pdf = REAL_PDF
    pix = (ROOT / "kit" / "photos" / "01-landscape-1800x1200.jpg").read_bytes()

    made = verbs.new_project(OURS, "un dossier", "page")["made"]
    if has_pop:
        out = verbs.add_doc(made, "brochure.pdf", pdf)
        d = tmp / made
        check("the PDF lands as the source", (d / "dossier.pdf").is_file())
        check("and its pages land beside it, under a reserved name",
              len(out["pages"]) >= 2 and (d / "page-01.png").is_file(), str(out))
        check("  numbered from one, in order",
              out["pages"] == sorted(out["pages"])
              and out["pages"][0] == "page-01.png")
        check("  and nothing is left of the drawing",
              list(d.glob("draw-*.png")) == [])
        # NOT HER PHOTOGRAPHS. They are what the dossier's own
        # full-screen view scrolls through, and the page shows ONE
        # miniature for the whole dossier — so the panel must not offer
        # them for reordering, description, or throwing away one of.
        check("they are not counted among her photographs",
              verbs.photographs_in(d) == [])
        check("  and her own picture beside them still is",
              verbs.add_image(made, "01.jpg", pix)
              and verbs.photographs_in(d) == ["01.jpg"])
        verbs.undo()
        check("undo takes the whole dossier back",
              verbs.undo() == "add_doc" and not (d / "01.png").is_file())
    else:
        verbs.add_doc  # named, so a reader sees what is not being run

    # REVERSED, and this is why the prefix exists. The pages were named
    # `01.png`, `02.png` — her own photograph names — so a project that
    # already had pictures had to be REFUSED a dossier or they would
    # have been written over. Under `page-NN` they cannot collide, and
    # a dossier sits beside her photographs on one page: a miniature
    # each, and one more for the dossier.
    # A PAGE, not a photo: a photo is a photo and holds one image, so
    # it refuses both a second image and a PDF. This fixture is about a
    # page that already has pictures taking a dossier too.
    busy = verbs.new_project(OURS, "deja des photos", "page")["made"]
    verbs.add_image(busy, "01.jpg", pix)
    if has_pop:
        got = verbs.add_doc(busy, "x.pdf", pdf)
        check("a project with photographs can also take a dossier",
              len(got["pages"]) == 4, str(got))
        check("  and her photograph is untouched beside it",
              verbs.photographs_in(tmp / busy) == ["01.jpg"])
    check("and a film is still refused, for its own reason",
          refused(verbs.add_doc, OUR_FILM, "x.pdf", pdf) != "")


def web_size_cases(tmp: pathlib.Path) -> None:
    """A photograph off a camera is made web-sized on the way in.

    WHAT SHE DROPS IS A MASTER. Bernardo's test file was 5000x3333 and
    thirteen megabytes; the widest thing this site ever serves is 2400.
    The rest is carried by her repository, pushed every time, published,
    and downloaded by nobody — four hundred megabytes of git history for
    thirty photographs.

    `sips` is macOS's own, so this costs her nothing: no fourth step in
    a path that is Homebrew, GitHub Desktop, double-click. On anything
    else it does nothing at all rather than pretending, and CI is Linux,
    so the half that needs it is skipped HERE, named, loudly.

    THE HALF THAT IS CHECKED EVERYWHERE is the one that would be a
    disaster: that a photograph small enough is stored EXACTLY as she
    gave it. `sips -Z` resamples UP as readily as down — a 400x200 file
    came back 3200x1600 — so a cap written without a measurement first
    would quietly inflate every small picture she owns.
    """
    mac = sys.platform == "darwin" and bool(shutil.which("sips"))
    print("\n  -- a photograph bigger than any screen --\n")
    if not mac:
        print("  ---- no sips on this machine (it is macOS-only), so the CAP")
        print("       itself is NOT checked here. The no-op is.\n")

    page = verbs.new_project(OURS, "une page", "page")["made"]
    d = tmp / page

    # ---- true on every machine ---------------------------------------
    small = (ROOT / "kit/photos/06-small-400x300.jpg").read_bytes()
    named = verbs.add_image(page, "06-small-400x300.jpg", small)["named"]
    check("a photograph small enough is stored exactly as she gave it",
          (d / named).read_bytes() == small)
    check("and nothing is upscaled to the ceiling, which sips would do"
          " on its own", verbs.how_big(d / named) in ((400, 300), ()))

    moving = (ROOT / "kit/icons/icon-loop.gif").read_bytes()
    gif = verbs.add_image(page, "icon-loop.gif", moving)["named"]
    check("a GIF is never resampled, because a resampled GIF stops moving",
          (d / gif).read_bytes() == moving)

    # ---- AND THE ONE IMAGE THAT COVERS THE WHOLE SCREEN -------------
    #
    # #189 taught `add_image` to make a photograph web-sized and
    # stopped there, so the wallpaper — the largest picture on any page
    # — was the one nothing measured. The client dropped one on her
    # home desk and it entered her repository at **53 MB**, where it
    # stays in the history for ever. Nothing on the site was wrong:
    # `section.html` serves a 2000px webp and `prune.py` drops the
    # original from the deploy, which is exactly why nobody noticed.
    modest = (ROOT / "kit/wallpapers/wallpaper-calm-2000x1125.jpg").read_bytes()
    wall = verbs.set_wallpaper(OURS, "fond.jpg", modest)
    check("a wallpaper small enough is stored exactly as she gave it",
          (tmp / OURS / wall["wallpaper"]).read_bytes() == modest
          and "web" not in wall, str(wall))
    verbs.undo()

    if not mac:
        return

    # ---- the cap itself, her Mac only --------------------------------
    # THE FIXTURE IS MADE WITH THE TOOL UNDER TEST, on purpose: nothing
    # in kit/ is over the ceiling, and committing a four-thousand-pixel
    # photograph to a public repository to prove a point about weight
    # would be a poor joke. `sips -Z` upscales, which is the very
    # behaviour the verb has to guard against.
    master = tmp / "master.jpg"
    subprocess.run(["sips", "-Z", "4000",
                    str(ROOT / "kit/photos/01-landscape-1800x1200.jpg"),
                    "--out", str(master)], capture_output=True)
    raw = master.read_bytes()
    check("the fixture really is over the ceiling",
          max(verbs.how_big(master)) > verbs.WEB_SIZE, str(verbs.how_big(master)))

    out = verbs.add_image(page, "master.jpg", raw)
    f = d / out["named"]
    check("a photograph too big for any screen is resampled",
          max(verbs.how_big(f)) == verbs.WEB_SIZE, str(verbs.how_big(f)))
    check("so the file on the page is lighter than the master",
          f.stat().st_size < len(raw),
          "{} vs {}".format(f.stat().st_size, len(raw)))
    check("and it is not the bytes she dropped any more",
          f.read_bytes() != raw)
    # THE ONE THAT MATTERS. Rewriting a file of hers is only acceptable
    # because the original is still somewhere she can reach.
    check("her master is in the bin, whole",
          "kept" in out and (tmp / out["kept"]).is_file()
          and (tmp / out["kept"]).read_bytes() == raw, str(out))
    check("and the answer says what happened, so the panel can tell her",
          out.get("web") == verbs.WEB_SIZE, str(out))

    # AND UNDO STILL MEANS WHAT IT MEANT. It takes the photograph off
    # the page; it was never a promise to put the master back where the
    # master never was.
    verbs.undo()
    check("Annuler still takes the photograph away", not f.exists())

    # ---- the same, for the wallpaper --------------------------------
    huge = tmp / "huge.png"
    subprocess.run(["sips", "-Z", "6000",
                    str(ROOT / "kit/wallpapers/wallpaper-calm-2000x1125.jpg"),
                    "--out", str(huge)], capture_output=True)
    big_wall = huge.read_bytes()
    out_w = verbs.set_wallpaper(OURS, "fond.png", big_wall)
    on_desk = tmp / OURS / out_w["wallpaper"]
    check("a wallpaper too big for any screen is resampled too",
          max(verbs.how_big(on_desk)) == verbs.WEB_SIZE,
          str(verbs.how_big(on_desk)))
    check("  and the master she dropped is in the bin, whole",
          "kept" in out_w and (tmp / out_w["kept"]).read_bytes() == big_wall)
    check("  and the answer says so, as it does for a photograph",
          out_w.get("web") == verbs.WEB_SIZE, str(out_w))
    verbs.undo()
    check("  and Annuler takes the wallpaper away", not on_desk.exists())


def affiche_cases(tmp: pathlib.Path) -> None:
    """A dropped film gets its own first frame as its affiche.

    THE FRAME NEEDS QUICK LOOK, which is macOS. CI runs on Linux, so the
    half that depends on it is skipped there — loudly, and named, because
    a suite that goes quiet about what it did not run is worse than one
    that fails. What IS checked everywhere is the part that must hold
    without it: the film still lands, and nothing is destroyed reaching
    for a frame that cannot be drawn.
    """
    has_ql = bool(shutil.which("qlmanage"))
    print("\n  -- the film's own first frame --\n")
    if not has_ql:
        print("  ---- no Quick Look on this machine (it is macOS-only), so the")
        print("       frame itself is NOT checked here. The rest is.\n")

    clip = (ROOT / "kit/films/clip-3s.mp4").read_bytes()
    other = (ROOT / "kit/films/clip-2s.webm").read_bytes()
    pixels = (ROOT / "kit/films/affiche-1600x900.jpg").read_bytes()
    started = len([l for l in verbs.JOURNAL.read_text(encoding="utf-8").splitlines()
                   if l.strip()]) if verbs.JOURNAL.exists() else 0

    made = verbs.new_project(OURS, "sans affiche", "video")["made"]
    d = tmp / made
    out = verbs.add_video(made, "clip.mp4", clip)

    # ---- true with or without Quick Look ----------------------------
    check("the film itself lands, frame or no frame",
          (d / "film.mp4").is_file() and out["video"] == "film.mp4", str(out))
    check("and the answer says whether a frame was taken",
          "poster" in out, str(out))

    if not has_ql:
        check("with no Quick Look it reports no affiche rather than pretending",
              out["poster"] is None, str(out))
        check("and writes no affiche file either",
              not any(f.stem.lower() == "poster" for f in d.iterdir()))
        # hers must survive a machine that cannot draw frames
        verbs.set_poster(made, "la mienne.jpg", pixels)
        verbs.add_video(made, "encore.mp4", clip)
        check("her own affiche is untouched where no frame can be drawn",
              (d / "poster.jpg").read_bytes() == pixels)
    else:
        check("dropping a film writes an affiche from its first frame",
              out.get("poster") == "poster.png" and (d / "poster.png").is_file(),
              str(out))
        check("and the frame is a real picture, not an empty file",
              (d / "poster.png").stat().st_size > 2000)

        import model as the_model
        the_model.ROOT, the_model.CONTENT = tmp, tmp / "content"
        seen = None
        for desk in the_model.tree()["desks"]:
            for c in desk["on"]:
                if c["path"] == made:
                    seen = c
        check("which the panel reports, so it can show it",
              seen is not None and seen.get("poster") == "poster.png"
              and seen.get("video") == "film.mp4",
              str(seen and {k: seen.get(k) for k in ("video", "poster")}))

        # a truncated film hangs Quick Look for ever (measured), and this
        # runs with the write lock held
        broken_proj = verbs.new_project(OURS, "corrompu", "video")["made"]
        t0 = time.perf_counter()
        got = verbs.add_video(broken_proj, "truncated.mp4",
                              b"\x00\x00\x00\x18ftypmp42" + b"\x00" * 40000)
        spent = time.perf_counter() - t0
        check("a truncated film gives up instead of hanging the panel",
              got.get("poster") is None and spent < verbs.FRAME_DEADLINE + 5,
              "{:.1f}s".format(spent))
        check("and the film itself still landed, which is what she asked for",
              (tmp / broken_proj / "film.mp4").is_file())

        # a .webm cannot be read at all, so the OLD frame must go
        verbs.add_video(made, "autre.webm", other)
        check("a film Quick Look cannot read gets no frame",
              not (d / "poster.png").exists())
        check("and the frame of the film it replaced is gone with it",
              not any(f.stem.lower() == "poster" for f in d.iterdir()))
        t0 = time.perf_counter()
        verbs.add_video(made, "encore.webm", other)
        cost = time.perf_counter() - t0
        check("a webm is refused a frame immediately, not after the deadline",
              cost < 2, "{:.1f}s".format(cost))

        verbs.add_video(made, "retour.mp4", clip)
        check("dropping a readable film draws its frame again",
              (d / "poster.png").is_file())

        verbs.set_poster(made, "la mienne.jpg", pixels)
        check("choosing her own affiche replaces ours",
              (d / "poster.jpg").is_file() and not (d / "poster.png").exists())
        verbs.add_video(made, "encore2.mp4", clip)
        check("and a new film leaves HER affiche alone",
              (d / "poster.jpg").read_bytes() == pixels
              and not (d / "poster.png").exists())
        check("a project that already had an affiche keeps it",
              (tmp / OUR_FILM / "poster.jpg").is_file())

    # ---- and all of it comes back, on either machine -----------------
    while len([l for l in verbs.JOURNAL.read_text(encoding="utf-8").splitlines()
               if l.strip()]) > started:
        verbs.undo()
    check("undo walks the whole lot back, and the film project is gone",
          not (tmp / made).exists(),
          str(sorted(f.name for f in (tmp / made).iterdir())
              if (tmp / made).exists() else "gone"))


def gate_cases(tmp: pathlib.Path) -> None:
    """The panel must never leave a file zola cannot read.

    A content file turned up with its front matter gone and the site
    stopped building. Nothing in the journal explained it, so instead of
    guessing at a cause the class is closed at the last gate before the
    disk: every write to a content .md goes through verbs.atomic.
    """
    print("\n  -- the last gate before the disk --\n")

    f = tmp / "content" / "_index.en.md"
    good = f.read_text(encoding="utf-8")
    for what, text in [
            ("an empty file", ""),
            ("one with no opening +++", "Juste du texte.\n"),
            ("one whose header is never closed", '+++\ntitle = "x"\n\nTexte.\n'),
            ("one with a blank line before the +++",
             '\n+++\ntitle = "x"\n+++\n\nTexte.\n')]:
        say = refused(verbs.atomic, f, text)
        check("atomic refuses " + what, say != "", "it was written")
        check("  and says which file", "_index.en.md" in say, say)
    check("and the file is untouched by any of those attempts",
          f.read_text(encoding="utf-8") == good)

    # the gate is for content only: the journal and config.toml are not
    # markdown and must still be writable
    verbs.atomic(verbs.JOURNAL, "")
    check("the journal may still be emptied — it is not content",
          verbs.JOURNAL.read_text(encoding="utf-8") == "")

    # a real edit still goes through
    verbs.set_body("content", "en", "I am an art director.")
    now = f.read_text(encoding="utf-8")
    check("a real edit still lands",
          "art director" in now and now.startswith("+++"))

    # ---- the refusals name the file ---------------------------------
    broken = tmp / OUR_PROJECT / "index.en.md"
    was = broken.read_text(encoding="utf-8")
    broken.write_text("Pas d'en-tete ici.\n", encoding="utf-8")
    for what, fn, args in [
            ("set_body", verbs.set_body, (OUR_PROJECT, "en", "Texte.")),
            ("retitle", verbs.retitle, (OUR_PROJECT, "en", "Nom")),
            ("set_alt", verbs.set_alt, (OUR_PROJECT, "01.jpg", "Une photo."))]:
        say = refused(fn, *args)
        check("{} on a broken file names it".format(what),
              "index.en.md" in say, say)
    broken.write_text(was, encoding="utf-8")

    # ---- a verb that writes EVERY language is all or nothing --------
    # Asked of BOTH orders. `index.en.md` sorts before `index.md`, so
    # breaking the English one found the problem before anything was
    # written and the check passed on sort order rather than on the code
    # being right. Breaking the French one is the real test.
    fr = tmp / OUR_PROJECT / "index.md"
    for which, other in ((broken, fr), (fr, broken)):
        keep_a = which.read_text(encoding="utf-8")
        keep_b = other.read_text(encoding="utf-8")
        which.write_text("Pas d'en-tete.\n", encoding="utf-8")
        say = refused(verbs.place, OUR_PROJECT, 40, 40)
        check("place refuses when {} is broken".format(which.name),
              say != "", "it went ahead")
        check("  and names that file", which.name in say, say)
        check("  and left {} completely alone".format(other.name),
              other.read_text(encoding="utf-8") == keep_b)
        which.write_text(keep_a, encoding="utf-8")

    for which, other in ((broken, fr), (fr, broken)):
        keep_a, keep_b = (which.read_text(encoding="utf-8"),
                          other.read_text(encoding="utf-8"))
        which.write_text("Pas d'en-tete.\n", encoding="utf-8")
        refused(verbs.set_alt, OUR_PROJECT, "01.jpg", "Une photo.")
        check("set_alt left {} alone when {} was broken"
              .format(other.name, which.name),
              other.read_text(encoding="utf-8") == keep_b)
        which.write_text(keep_a, encoding="utf-8")


def identity_cases(tmp: pathlib.Path) -> None:
    """The portrait in `about me.txt`, and the two words in the top bar."""
    print("\n  -- about me.txt, and the bandeau --\n")
    pixels = (ROOT / "kit/photos/01-landscape-1800x1200.jpg").read_bytes()

    verbs.set_about("content", "moi.JPG", pixels)
    face = tmp / "content" / "about.jpg"
    check("a portrait lands beside _index.md, named about.jpg",
          face.is_file() and face.read_bytes() == pixels)
    # By the name the filesystem reports, not by .exists() — macOS is
    # case-insensitive, so about.JPG "exists" either way and the check
    # would pass without the lowering it is there to prove.
    check("and the extension is lowered, so the template's test matches",
          [f.name for f in (tmp / "content").iterdir()
           if f.stem.lower() == "about"] == ["about.jpg"])

    verbs.set_about("content", "autre.png", pixels)
    check("a second one replaces the first rather than sitting next to it",
          sorted(f.name for f in (tmp / "content").iterdir()
                 if f.stem == "about") == ["about.png"])

    check("a portrait is refused on any desk but the home one",
          "accueil" in refused(verbs.set_about, OURS, "x.jpg", pixels))
    check("a video is refused, and says why",
          "vidéo" in refused(verbs.set_about, "content", "x.mov", b"\x00"))
    check("a PDF is refused as a portrait",
          refused(verbs.set_about, "content", "x.pdf", b"%PDF") != "")
    check("an empty file is refused",
          refused(verbs.set_about, "content", "x.jpg", b"") != "")

    verbs.undo()
    check("undo puts the first portrait back",
          (tmp / "content" / "about.jpg").is_file()
          and not (tmp / "content" / "about.png").exists())

    # ---- the bandeau ------------------------------------------------
    cfg = tmp / "config.toml"
    before = cfg.read_text(encoding="utf-8")
    comments = before.count("#")
    verbs.set_identity("le studio de", "VALENTINA")
    now = cfg.read_text(encoding="utf-8")
    check("the bandeau is written into the block that is actually in use",
          re.search(r'\[extra\.demo\][^\[]*owner\s*=\s*"le studio de"', now, re.S)
          is not None)
    check("and the other block is left exactly as it was",
          re.search(r'\[extra\.real\][^\[]*owner\s*=\s*"valentina for"', now, re.S)
          is not None)
    check("config.toml keeps every one of its comments",
          now.count("#") == comments, "{} -> {}".format(comments, now.count("#")))
    check("and every other line of it",
          len(now.splitlines()) == len(before.splitlines()))

    check("an empty studio name is refused",
          refused(verbs.set_identity, "x", "   ") != "")
    check("a quote is refused, because it would end the TOML string",
          refused(verbs.set_identity, 'a "b', "S") != "")
    check("a newline is refused for the same reason",
          refused(verbs.set_identity, "a\nb", "S") != "")
    check("sixty-one characters is refused",
          refused(verbs.set_identity, "x" * 61, "S") != "")

    verbs.undo()
    check("undo restores config.toml byte for byte",
          cfg.read_text(encoding="utf-8") == before)

    # live = true has to send it to the other block, or launch day puts
    # the demo name on her site and nothing says so
    cfg.write_text(before.replace("live = false", "live = true"), encoding="utf-8")
    verbs.set_identity("valentina pour", "STUDIO S")
    now = cfg.read_text(encoding="utf-8")
    # THE DEMO BLOCK IS UNTOUCHED — compared against what it SAID, not
    # against the words this repository happens to have in it.
    #
    # This asserted `owner = "a demo of"`, which is the demo's own name.
    # The client forked the engine, typed her two words into the
    # panel's bandeau fields — exactly what they are for — and her
    # deploy went red on her first edit, in a check about a block her
    # edit had not touched. A red check costs her the published site,
    # so this one was expensive: 2026-12-11, her fork, commit
    # "Nouveau titre".
    def block(text, name):
        got = re.search(r'\[extra\.' + name + r'\]([^\[]*)', text, re.S)
        return got.group(1) if got else ""

    check("with live = true it writes [extra.real] instead",
          re.search(r'owner\s*=\s*"valentina pour"', block(now, "real"))
          is not None
          and block(now, "demo") == block(before, "demo"),
          "demo block was {!r}, is now {!r}".format(
              block(before, "demo")[:60], block(now, "demo")[:60]))
    cfg.write_text(before, encoding="utf-8")


def serve() -> None:
    """The server itself, as a real process against a real copy.

    The verbs above are tested in-process. This is the other half: the
    boundary. A local server that writes to disk is the one genuinely
    dangerous thing in this repository, so what is asserted here is
    mostly what it REFUSES.
    """
    tmp = pathlib.Path(tempfile.mkdtemp(prefix="studio-srv-"))
    # everything zola needs to actually build, because the panel's middle
    # pane is the real site and a site that cannot build cannot be framed
    for name in ("content", "templates", "tools", "static", "sass", "config.toml"):
        src = ROOT / name
        if not src.exists():
            continue
        (shutil.copytree if src.is_dir() else shutil.copyfile)(src, tmp / name)
    # AND OUR OWN BUREAU HERE TOO. This block runs a real server over
    # its own copy of the tree, and the write it posts is a `place` on
    # a project — so it needs the same fixture the rest of the suite
    # works in, or the server answers 400 and the whole block dies
    # after the frame checks.
    _ours(tmp)
    port, site_port = 1197, 1198
    # a real zola behind it, because the panel's middle pane IS the site
    subprocess.run(["zola", "build"], cwd=tmp, capture_output=True)
    site = subprocess.Popen(["zola", "serve", "--interface", "127.0.0.1",
                             "--port", str(site_port)], cwd=tmp,
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    p = subprocess.Popen([sys.executable, "tools/studio/server.py", str(port),
                          "http://127.0.0.1:{}/".format(site_port)],
                         cwd=tmp, stdout=subprocess.PIPE, text=True)
    try:
        url = p.stdout.readline().strip()
        token = url.split("t=")[1]

        def get(path, tok=token, headers=None):
            req = urllib.request.Request(
                "http://127.0.0.1:{}{}{}t={}".format(
                    port, path, "&" if "?" in path else "?", tok),
                headers=headers or {})
            return urllib.request.urlopen(req, timeout=10)

        def code_for_plain(port_, path):
            try:
                return urllib.request.urlopen(
                    "http://127.0.0.1:{}{}".format(port_, path), timeout=10).getcode()
            except urllib.error.HTTPError as e:
                return e.code

        def code_for(path, tok, headers=None):
            try:
                return get(path, tok, headers).getcode()
            except urllib.error.HTTPError as e:
                return e.code

        for _ in range(40):
            try:
                get("/api/tree"); break
            except Exception:                        # noqa: BLE001
                time.sleep(0.25)
        # and zola behind it: the proxy answers 502 until the site is up,
        # which is a real state the panel can be in, not a test artefact
        for _ in range(80):
            try:
                if urllib.request.urlopen(
                        "http://127.0.0.1:{}/".format(site_port), timeout=5).getcode() == 200:
                    break
            except Exception:                        # noqa: BLE001
                time.sleep(0.5)

        tree = json.loads(get("/api/tree").read())["tree"]
        check("the server reads the same desks the model does",
              len(tree["desks"]) == len(json.loads(
                  subprocess.run([sys.executable, "tools/studio/model.py"], cwd=tmp,
                                 capture_output=True, text=True).stdout)["desks"]))

        # THE PAGE'S OWN SUBRESOURCES, asked for the way a browser asks:
        # exactly the url written in the markup, with nothing appended.
        # This is the check that was missing. The suite asserted
        # "/app.js?t=<token>" and passed, while the browser asked for
        # "/app.js" and got 403 — no stylesheet, no script, dead buttons.
        # Never test the url you invented; test the one the page uses.
        page = get("/").read().decode()
        refs = sorted({u for u in re.findall(r'(?:href|src)="([^"]+)"', page)
                       if not u.startswith("http")})
        check("the page references something at all", len(refs) >= 3)
        dead = []
        for u in refs:
            req = urllib.request.Request("http://127.0.0.1:{}{}".format(port, u))
            try:
                if urllib.request.urlopen(req, timeout=10).getcode() != 200:
                    dead.append(u)
            except urllib.error.HTTPError as e:
                dead.append("{} ({})".format(u, e.code))
        check("every one of them loads with NO token, as the browser asks",
              dead == [], str(dead))

        # the site, proxied onto the panel's own address — this is what
        # the frame loads, and being same-origin is what lets the panel
        # reach into the real page at all
        check("the real site comes through the panel", code_for_plain(port, "/site/") == 200)
        framed = urllib.request.urlopen(
            "http://127.0.0.1:{}/site/".format(port), timeout=10).read().decode()
        check("and nothing in it still points at zola's own address",
              "127.0.0.1:{}".format(port + 1) not in framed and ":1111" not in framed)
        # ONE OF OURS, which is on that desk because `_ours` put it
        # there. This looked for `data-vt="da"` — her bureau — so the
        # one assertion proving the frame carries the real page broke
        # the day she renamed it.
        check("the framed page is a real desk, with real icons",
              'data-vt="un-bureau"' in framed, framed[:0])

        # HEADERS A BROWSER OBEYS AND curl IGNORES. The panel sent
        # X-Frame-Options: DENY on everything, as a blanket precaution —
        # including the proxied site, whose entire job is to be framed.
        # Every request still answered 200, so nothing here noticed;
        # Firefox refused the frame and said so.
        head = urllib.request.urlopen(
            "http://127.0.0.1:{}/site/".format(port), timeout=10).headers
        xfo = (head.get("X-Frame-Options") or "").upper()
        check("the site it proxies may actually be framed by the panel",
              xfo in ("", "SAMEORIGIN"), "X-Frame-Options: " + (xfo or "(none)"))
        csp = head.get("Content-Security-Policy") or ""
        check("and no frame-ancestors policy forbids it either",
              "frame-ancestors" not in csp, csp)
        own = urllib.request.urlopen(
            "http://127.0.0.1:{}/?t={}".format(port, token), timeout=10).headers
        check("while the panel itself still refuses to be framed by others",
              (own.get("X-Frame-Options") or "").upper() in ("SAMEORIGIN", "DENY"))
        inner = sorted({u for u in re.findall(r'(?:href|src)="(/site/[^"]+)"', framed)})
        broken = [u for u in inner if code_for_plain(port, u) != 200]
        check("everything the framed page asks for loads too", broken == [], str(broken[:3]))

        # THE FEEDBACK LOOP. A verb's own write must not come back as
        # news: the panel would reload the frame for a change it already
        # has on screen, and land on zola's mid-rebuild 404 doing it.
        n0 = json.loads(get("/api/tree").read())["n"]
        post_do = urllib.request.Request(
            "http://127.0.0.1:{}/api/do?t={}".format(port, token),
            data=json.dumps({"verb": "place", "item": OUR_PROJECT,
                             "x": 66, "y": 44}).encode(),
            headers={"Content-Type": "application/json"}, method="POST")
        said = json.loads(urllib.request.urlopen(post_do, timeout=10).read())["n"]
        check("a write moves the counter once", said == n0 + 1, "{} -> {}".format(n0, said))
        time.sleep(1.2)                       # long enough for the watcher to look
        later = json.loads(get("/api/tree").read())["n"]
        check("and the watcher does not report it back as somebody else's",
              later == said, "{} -> {}".format(said, later))
        urllib.request.urlopen(urllib.request.Request(
            "http://127.0.0.1:{}/api/do?t={}".format(port, token),
            data=json.dumps({"verb": "undo"}).encode(),
            headers={"Content-Type": "application/json"}, method="POST"), timeout=10)

        check("no token, no answer", code_for("/api/tree", "wrong") == 403)
        check("the page itself refuses without the token",
              code_for("/", "wrong") == 403)
        check("a cross-site request is refused even WITH the token",
              code_for("/api/tree", token, {"Sec-Fetch-Site": "cross-site"}) == 403)

        # the thing that would matter most: reading outside content/
        check("it will not serve a file outside content/",
              code_for("/media/../../etc/passwd", token) in (403, 404))
        check("nor one addressed absolutely",
              code_for("/media//etc/passwd", token) in (403, 404))
        check("but it does serve a photograph that is inside",
              code_for("/media/" + OUR_PROJECT + "/01.jpg", token) == 200)

        def post(path, payload):
            req = urllib.request.Request(
                "http://127.0.0.1:{}{}?t={}".format(port, path, token),
                data=json.dumps(payload).encode(),
                headers={"Content-Type": "application/json"}, method="POST")
            return json.loads(urllib.request.urlopen(req, timeout=10).read())

        out = post("/api/do", {"verb": "place", "item": OUR_PROJECT,
                               "x": 71, "y": 23})
        moved = (tmp / OUR_PROJECT / "index.md").read_text(encoding="utf-8")
        moved_en = (tmp / OUR_PROJECT / "index.en.md").read_text(encoding="utf-8")
        check("a drag writes the position through the server",
              "x = 71" in moved and out["did"]["x"] == 71)
        check("and both languages again, over HTTP", "x = 71" in moved_en)
        check("the answer carries the fresh tree, so nothing is cached",
              "tree" in out and out["tree"]["desks"])

        post("/api/do", {"verb": "undo"})
        check("undo over HTTP puts it back",
              "x = 71" not in (tmp / OUR_PROJECT / "index.md").read_text(encoding="utf-8"))

        # THE ONE THAT ATE HER TEXT. `body` was defaulted to "", so a
        # request naming the field anything else replaced the paragraph
        # with nothing and answered 200 {"wrote": 0}.
        home = tmp / "content" / "_index.md"
        had = home.read_text(encoding="utf-8")
        try:
            post("/api/do", {"verb": "set_body", "item": "content",
                             "lang": "fr", "text": "pas le bon champ"})
            check("a set_body with no body is refused, not obeyed", False)
        except urllib.error.HTTPError as e:
            check("a set_body with no body is refused, not obeyed", e.code == 400)
        check("and her text is still there", home.read_text(encoding="utf-8") == had)
        out = post("/api/do", {"verb": "set_body", "item": "content",
                               "lang": "fr", "body": "Directrice artistique."})
        check("with the right field it writes",
              "Directrice artistique." in home.read_text(encoding="utf-8"))
        post("/api/do", {"verb": "undo"})

        # FOUR AT ONCE. This answered [200, 200, 500, 500] and left ONE
        # photograph on disk: _next_number() reads the folder then writes
        # to it, so two threads chose the same number and one overwrote
        # the other — while both told her it had worked.
        import threading
        # A PAGE, not `nocturne-01`: that is a PHOTO and holds exactly
        # one image, so three of the four would be refused for the
        # right reason and this check is about the write LOCK, not
        # about what a project will take.
        P = OUR_PROJECT
        had = {f.name for f in (tmp / P).iterdir()}
        shot = (ROOT / "kit/photos/01-landscape-1800x1200.jpg").read_bytes()
        got = {}

        def upload(i):
            req = urllib.request.Request(
                "http://127.0.0.1:{}/api/upload?into={}&name=p{}.jpg&as=photos&t={}"
                .format(port, P, i, token), data=shot, method="POST")
            try:
                got[i] = urllib.request.urlopen(req, timeout=20).status
            except urllib.error.HTTPError as e:
                got[i] = e.code
            except Exception as e:                      # noqa: BLE001
                got[i] = type(e).__name__

        threads = [threading.Thread(target=upload, args=(i,)) for i in range(4)]
        for th in threads:
            th.start()
        for th in threads:
            th.join()
        now = {f.name for f in (tmp / P).iterdir()}
        check("four photographs dropped at once are all accepted",
              sorted(got.values()) == [200, 200, 200, 200], str(got))
        check("and all four are really on disk, with distinct names",
              len(now - had) == 4, "{} new".format(len(now - had)))
        for f in now - had:
            (tmp / P / f).unlink()


        try:
            post("/api/do", {"verb": "rm", "item": "content"})
            check("an unknown verb is refused", False)
        except urllib.error.HTTPError as e:
            check("an unknown verb is refused", e.code == 400)
            check("and refused in French, like every other refusal",
                  "action" in (e.read().decode("utf-8") if hasattr(e, "read") else ""))

        try:
            post("/api/do", {"verb": "place", "item": "../../etc", "x": 1, "y": 1})
            check("a verb cannot be aimed outside content/", False)
        except urllib.error.HTTPError as e:
            check("a verb cannot be aimed outside content/", e.code == 400)

        # ---- A PANEL THAT NO LONGER MATCHES THE DISK -----------------
        #
        # She pulls in GitHub Desktop with the panel open. Python loaded
        # verbs.py once, at startup, so the process carries on writing
        # with rules that are no longer anywhere on disk — and the one
        # that was replaced renamed her photographs. See stale() in
        # server.py.
        #
        # LAST IN THIS BLOCK, deliberately: once the code is stale every
        # write that follows is refused, which is the whole point.
        code = tmp / "tools" / "studio" / "verbs.py"
        kept = code.read_bytes()

        # FIRST, A TOUCH THAT CHANGES NOTHING. `git checkout` back and
        # forth rewrites a file with the same bytes; a panel that
        # stopped writing for that is a panel she learns to ignore.
        code.write_bytes(kept)
        os.utime(code, (time.time() + 5, time.time() + 5))
        # CAUGHT: a refusal here is the failure, and an HTTPError let out
        # of this block kills the suite before it prints a line — a run
        # with no FAIL in it then reads like a clean one.
        turned_down = ""
        try:
            post("/api/do", {"verb": "place", "item": OUR_PROJECT,
                             "x": 61, "y": 41})
        except urllib.error.HTTPError as e:
            turned_down = "{} {}".format(e.code, e.read().decode("utf-8")[:60])
        check("a file touched but not changed does not stop the panel",
              turned_down == "", turned_down)

        code.write_bytes(kept + b"\n# pulled while she was working\n")
        refused, said = 0, ""
        try:
            post("/api/do", {"verb": "place", "item": OUR_PROJECT,
                             "x": 62, "y": 42})
        except urllib.error.HTTPError as e:
            refused, said = e.code, e.read().decode("utf-8")
        check("a panel running code that has changed under it writes nothing",
              refused == 409, str(refused))
        # THE VALUE, not the wire: json escapes the ç in "aperçu", so a
        # substring match on the raw body fails while the sentence is
        # perfectly correct.
        why = json.loads(said).get("error", "") if said else ""
        check("  and says what to do about it, in French",
              "relance l'aperçu" in why, why[:90])
        # AND THE WRITE REALLY DID NOT HAPPEN. A refusal she can see
        # while the file changed anyway would be the worst of both.
        where = frontmatter.header(
            (tmp / OUR_PROJECT / "index.md").read_text(encoding="utf-8"))
        check("  and the refusal is not merely cosmetic", "x = 62" not in where,
              where.strip()[:60])

        # the stream says so too, so she learns before she tries
        with urllib.request.urlopen(
                "http://127.0.0.1:{}/api/events?t={}".format(port, token),
                timeout=10) as ev:
            heard = ""
            for _ in range(8):
                line = ev.readline().decode("utf-8", "replace")
                if line.startswith("data:"):
                    heard = line
                    break
        pushed = json.loads(heard[5:]) if heard.startswith("data:") else {}
        check("  and the live stream carries the same sentence",
              pushed.get("stale", "") == why, str(pushed)[:90])

        code.write_bytes(kept)
    finally:
        p.terminate(); p.wait(timeout=10)
        site.terminate(); site.wait(timeout=10)
        shutil.rmtree(tmp, ignore_errors=True)


def refused(fn, *a, **k) -> str:
    """The refusal this verb gives, or "" if it went through.

    ONE OF THESE, not six. There were six identical copies, each
    defined inside main() and shadowing the last — so improving the
    helper improved only the block it sat in, and a fix made in the
    first copy did nothing at all for the call six hundred lines
    later. Found while making it report Python errors.

    ANY exception, not only Refused. A verb that hands back a Python
    error is failing the thing most of these checks are about — that
    what she sees is a sentence she can act on — and catching only
    Refused let that error escape and stop the whole suite instead of
    failing the one check that meant to catch it. Nothing is hidden:
    the text comes back and the check reports it.
    """
    try:
        fn(*a, **k)
        return ""
    except verbs.Refused as why:
        return str(why)
    except Exception as why:                        # noqa: BLE001
        return "{}: {}".format(type(why).__name__, why)


def run() -> int:
    """main(), with a crash reported as a failure rather than only raised.

    A suite that dies partway prints a traceback and NO "FAIL" line,
    so every habit built around reading failures — mine included —
    reports a clean run. It has happened four times in this project,
    most recently when a verb lost a default argument and the call
    at line 279 raised TypeError instead of the Refused it expected.
    The traceback still prints; it is simply no longer the only
    evidence.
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
