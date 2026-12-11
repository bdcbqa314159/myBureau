#!/usr/bin/env python3
"""The dashboard's little server.

    python3 tools/studio/server.py [port]

Serves the dashboard, reads content/ for it, and performs the verbs in
verbs.py on its behalf. Nothing else. It holds no state: every request
re-reads the filesystem, because somebody editing a file in TextEdit has
to win over anything this remembers.

WHAT STOPS THIS BEING A HOLE IN HER MACHINE. It is a local server that
writes to disk, and any page open in her browser can send it a request.
So: bound to the loopback address only; a token minted at startup and
required on every single request, so a page that cannot read the address
bar cannot act; cross-site requests refused outright; and every path run
through verbs.inside(), which resolves symlinks and refuses anything that
is not under content/.
"""
from __future__ import annotations

import fcntl
import hashlib
import http.server
import json
import mimetypes
import pathlib
import secrets
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import model    # noqa: E402
import verbs    # noqa: E402

ROOT = HERE.parent.parent
TOKEN = secrets.token_urlsafe(24)

# bumped by the watcher; the event stream sends the number, and the
# dashboard re-reads when it changes. A counter rather than a description
# of what changed: the dashboard re-reads everything anyway, and a
# description would be a second opinion about the filesystem.
# preview.sh hunts for a free port, so the site is not always on 1111 and
# the panel must be told rather than guessing. Guessing is how "Voir le
# site" opens a dead tab on the second run of the day.
STATE = {"n": 0, "look": "", "site": "", "mark": None}


# Held for the length of any verb. See do_POST.
WRITING = threading.Lock()


# ---- THE PANEL'S OWN CODE, WHICH PYTHON LOADS ONCE -------------------
#
# `import verbs` happens at startup and never again. Pull, merge or
# switch branch while the panel is open and the process keeps running
# the code it loaded — so the panel obeys rules that no longer exist
# anywhere on disk, and nothing says so.
#
# It is not hypothetical. `reorder` used to rename her photographs into
# 01, 02, 03 to put them in order; that was replaced by a rank in the
# front matter (see verbs.reorder). A panel left running across that
# merge would still be renaming her files — writing with rules we had
# already decided were wrong, and reporting success.
#
# Her way in is to double-click, so she gets a fresh process every
# session; the hazard is the long-lived one, and a pull in GitHub
# Desktop is one click away from it at any moment.
#
# ONLY THE PYTHON. app.js, app.html and app.css are served fresh on
# every page load, so a browser reload already picks those up — holding
# writes for a change a reload fixes would be a stop sign she cannot
# obey.
#
# NO HOT RELOAD. Re-importing verbs.py under a running server means half
# the session wrote with the old module and half with the new, and one
# journal holding both. Quitting and reopening is a double-click.
PANEL_CODE = (HERE / "server.py", HERE / "verbs.py", HERE / "model.py")

STALE_SAYS = ("Le panneau a changé pendant qu'il tournait : il tient encore"
              " l'ancien code, alors il n'écrit plus rien. Ferme la fenêtre"
              " noire, relance l'aperçu, ouvre la nouvelle adresse — ton"
              " travail est sur le disque, rien n'est perdu.")


def code_stamp() -> tuple:
    """Cheap: what the filesystem says, without reading a byte."""
    out = []
    for f in PANEL_CODE:
        try:
            s = f.stat()
            out.append((s.st_mtime_ns, s.st_size))
        except OSError:
            out.append(None)                 # gone counts as changed
    return tuple(out)


def code_hash() -> str:
    """The bytes themselves, for when the stamp says something moved."""
    h = hashlib.sha256()
    for f in PANEL_CODE:
        try:
            h.update(f.read_bytes())
        except OSError:
            h.update(b"gone")
    return h.hexdigest()


AT_START = {"stamp": code_stamp(), "hash": code_hash()}


def stale() -> bool:
    """Is the code on disk no longer the code this process is running?

    Stat first, hash only when the stat moved: this is asked on every
    write and three times a second by the stream, and reading 110 KB
    for an answer that is almost always no would be silly.

    THE BYTES DECIDE, not the timestamp. `git checkout` back and forth
    rewrites a file with the same contents, and a panel that cried
    stale at that would be a panel she learns to ignore. A touch with
    nothing changed updates the stamp instead, so the fast path comes
    back.
    """
    now = code_stamp()
    if now == AT_START["stamp"]:
        return False
    if code_hash() == AT_START["hash"]:
        AT_START["stamp"] = now
        return False
    return True


def fingerprint() -> int:
    stamp = []
    for p in sorted((ROOT / "content").rglob("*")):
        try:
            s = p.stat()          # once, not twice: this runs every 0.4s
            stamp.append((str(p), s.st_mtime_ns, s.st_size))
        except OSError:
            pass
    return hash(tuple(stamp))


def watch() -> None:
    """Notice that content/ changed, WHOEVER changed it — except us.

    A verb writes a file, so the watcher sees it a moment later and would
    report it as news. The panel then reloads the frame for a change it
    made itself and already has on screen — which is the whole thing we
    are trying not to do. So a verb leaves its own fingerprint behind on
    the way out, and this only counts what does not match it.
    """
    while True:
        now = fingerprint()
        if STATE["mark"] is not None and now != STATE["mark"]:
            STATE["n"] += 1
        STATE["mark"] = now
        time.sleep(0.4)


def look() -> str:
    try:
        r = subprocess.run([sys.executable, "tools/look.py"], cwd=ROOT,
                           capture_output=True, text=True, timeout=30)
        return (r.stdout or r.stderr).strip()
    except Exception as exc:                        # noqa: BLE001
        return "look.py did not run: {}".format(exc)


class Studio(http.server.BaseHTTPRequestHandler):
    server_version = "myBureau-studio"

    def log_message(self, *a):          # the terminal is hers, keep it quiet
        pass

    # ---- plumbing ---------------------------------------------------
    def send(self, code: int, body: bytes, kind: str = "text/plain; charset=utf-8",
             extra: dict = None) -> None:
        self.send_response(code)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(body)))
        # this page is a tool, not a document: nothing about it should be
        # cached, embedded, or sent anywhere
        self.send_header("Cache-Control", "no-store")
        # SAMEORIGIN, not DENY. The panel frames the site it proxies, and
        # that frame is this same address — DENY refused it, which is what
        # Firefox was complaining about. Another site still cannot frame
        # the panel, which is the thing worth preventing.
        self.send_header("X-Frame-Options", "SAMEORIGIN")
        self.send_header("Referrer-Policy", "no-referrer")
        for k, v in (extra or {}).items():
            self.send_header(k, v)
        self.end_headers()
        try:
            self.wfile.write(body)
        except (BrokenPipeError, ConnectionResetError):
            pass

    def oops(self, code: int, why: str) -> None:
        self.send(code, json.dumps({"error": why}).encode("utf-8"),
                  "application/json; charset=utf-8")

    def allowed(self, q: dict) -> bool:
        # a page on another origin can POST without being able to READ the
        # address bar, so the token is what makes forgery impossible
        if (q.get("t") or [None])[0] != TOKEN and self.headers.get("X-Studio") != TOKEN:
            return False
        if self.headers.get("Sec-Fetch-Site") in ("cross-site", "same-site"):
            return False
        return True

    # ---- reading ----------------------------------------------------
    def do_GET(self) -> None:
        u = urllib.parse.urlparse(self.path)
        q = urllib.parse.parse_qs(u.query)
        path = u.path

        if path == "/":
            if (q.get("t") or [None])[0] != TOKEN:
                return self.send(403, "Ouvre l'adresse que la fenêtre noire a "
                                  "affichée — elle change à chaque fois."
                             .encode("utf-8"))
            return self.file(HERE / "app.html", "text/html; charset=utf-8")

        # ---- the shell, served without a token -----------------------
        # A <link> and a <script> in the page cannot carry one: the browser
        # asks for exactly the url written in the markup. These two hold no
        # content of hers — they are the panel's own code. The token still
        # guards everything that reads or writes HER work: /api/*, /media/*
        # and /site/*.
        if path == "/app.css":
            return self.file(HERE / "app.css", "text/css; charset=utf-8")
        if path == "/app.js":
            return self.file(HERE / "app.js", "text/javascript; charset=utf-8")
        # The framed site carries NO token, and cannot: the iframe's src is
        # written in the markup, and every link inside the page is a plain
        # href. That is not a hole being opened — `zola serve` is already
        # serving these exact bytes on its own port with no token at all,
        # on the same loopback address. The proxy adds a second door to a
        # room that was never locked, not a door to a new room.
        if path == "/site" or path.startswith("/site/"):
            return self.proxy(path[len("/site"):] or "/")
        # ---- everything past here is her work, or acts on it ---------
        if not self.allowed(q):
            return self.oops(403, "no")
        if path == "/api/tree":
            body = json.dumps({"tree": model.tree(), "n": STATE["n"],
                               "site": STATE["site"]},
                              ensure_ascii=False).encode("utf-8")
            return self.send(200, body, "application/json; charset=utf-8")
        if path == "/api/look":
            STATE["look"] = look()
            return self.send(200, json.dumps({"look": STATE["look"]}).encode("utf-8"),
                             "application/json; charset=utf-8")
        if path == "/api/events":
            return self.stream()
        if path.startswith("/media/"):
            return self.media(urllib.parse.unquote(path[len("/media/"):]))
        return self.oops(404, "cette adresse n'existe pas.")

    def file(self, p: pathlib.Path, kind: str) -> None:
        if not p.is_file():
            return self.oops(404, "il manque " + p.name)
        self.send(200, p.read_bytes(), kind)

    def media(self, rel: str) -> None:
        try:
            f = verbs.inside(rel)
        except verbs.Refused as exc:
            return self.oops(403, str(exc))
        if not f.is_file():
            return self.oops(404, "ce fichier n'existe pas.")
        kind = mimetypes.guess_type(f.name)[0] or "application/octet-stream"
        self.send(200, f.read_bytes(), kind)

    def proxy(self, rest: str) -> None:
        """The real site, served from the panel's own address.

        Not a screenshot and not a second renderer: this IS the page zola
        built, fetched and handed on. Which means the panel can reach into
        it — same origin — and make the icons it really rendered draggable.
        There is one renderer in this project and it stays that way.

        EVERY absolute url is rewritten, not just the links. The page
        carries `default-src 'self'`, and once the document sits on this
        address `self` means THIS address — so a stylesheet still pointing
        at zola's port would be blocked by the site's own policy. Rewriting
        all of it keeps the page whole and its policy honest.

        The cost is zola's live-reload, whose socket no longer finds its
        way home. The panel reloads the frame itself when the watcher says
        content changed, which is one mechanism instead of two.
        """
        site = STATE["site"].rstrip("/")
        try:
            if not site:
                raise OSError("no site address")
            with urllib.request.urlopen(site + rest, timeout=20) as r:
                kind = r.headers.get("Content-Type", "application/octet-stream")
                body = r.read()
        except urllib.error.HTTPError as e:
            return self.send(e.code, b"", "text/plain")
        except Exception:                           # noqa: BLE001
            # This lands INSIDE the frame, where she is looking. A JSON
            # blob with a Python error in it tells her nothing she can
            # act on; a sentence does. Editing still works meanwhile —
            # only the preview is missing.
            return self.send(502, (
                "<!doctype html><meta charset=utf-8>"
                "<style>body{font:14px/1.5 system-ui;margin:3rem;color:#444}"
                "b{color:#111}</style>"
                "<p><b>Le site ne répond pas.</b></p>"
                "<p>Il est reconstruit en ce moment, ou la fenêtre noire a été "
                "fermée. Tu peux continuer à modifier : tout est enregistré. "
                "L'aperçu reviendra tout seul.</p>"
            ).encode("utf-8"), "text/html; charset=utf-8")
        if kind.split(";")[0] in ("text/html", "text/css", "application/javascript",
                                  "text/javascript", "application/json"):
            body = body.decode("utf-8", "replace").replace(site, "/site").encode("utf-8")
        self.send(200, body, kind)

    def stream(self) -> None:
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        seen = -1
        # TOLD BEFORE SHE TRIES, rather than when a write is refused.
        # She finds out by being refused otherwise, which is the moment
        # she has already done the work.
        told = None
        beat = time.time()
        while True:
            try:
                now = stale()
                if STATE["n"] != seen or now != told:
                    seen, told = STATE["n"], now
                    self.wfile.write((
                        "data: " + json.dumps(
                            {"n": seen, "stale": STALE_SAYS if now else ""})
                        + "\n\n").encode())
                    self.wfile.flush()
                elif time.time() - beat > 15:
                    # a comment line, so a proxy or a sleeping laptop does
                    # not quietly drop the connection
                    self.wfile.write(b": still here\n\n")
                    self.wfile.flush()
                    beat = time.time()
                time.sleep(0.3)
            except (BrokenPipeError, ConnectionResetError, OSError):
                return

    # ---- writing ----------------------------------------------------
    def do_POST(self) -> None:
        u = urllib.parse.urlparse(self.path)
        q = urllib.parse.parse_qs(u.query)
        if not self.allowed(q):
            return self.oops(403, "no")
        # NOTHING IS WRITTEN BY A PANEL THAT NO LONGER MATCHES THE DISK.
        # Warning alone would not do: the harm is not that she is
        # confused, it is that an old verb writes under rules we have
        # replaced. 409, because the state of the world and the state of
        # this process disagree.
        #
        # READING IS LEFT ALONE on purpose. She can still look at her
        # site, open things and read her own words; only writing stops.
        # A panel that went blank would read as "I have lost my work".
        if stale():
            return self.oops(409, STALE_SAYS)
        length = int(self.headers.get("Content-Length") or 0)
        if length > 64 * 1024 * 1024:
            return self.oops(413, "ce fichier est très lourd.")
        raw = self.rfile.read(length) if length else b""

        # ONE WRITER AT A TIME, for the whole verb AND the fingerprint it
        # stamps afterwards.
        #
        # Four photographs dropped at once used to answer [200, 200, 500,
        # 500] and leave ONE file on disk: _next_number() reads the folder
        # and then writes to it, so two threads pick 04 and one overwrites
        # the other — and both tell her it worked. The panel's own loop
        # awaits each upload, so it took a second tab or an impatient
        # double-click, and then it lost a photograph quietly.
        #
        # Serialising writes costs nothing here: there is one person at
        # one desk, and the slowest verb is a 64MB file hitting an SSD.
        with WRITING:
            return self.write(u, q, raw)

    def write(self, u, q: dict, raw: bytes) -> None:
        try:
            if u.path == "/api/upload":
                into = (q.get("into") or [""])[0]
                name = (q.get("name") or [""])[0]
                how = (q.get("as") or [""])[0]
                if how == "wallpaper":
                    out = verbs.set_wallpaper(into, name, raw)
                elif how == "doc":
                    out = verbs.add_doc(into, name, raw)
                elif how == "about":
                    out = verbs.set_about(into, name, raw)
                # `icon`, `icon-folder`, `icon-gif`: the drop target she
                # used, which is the one thing the bytes cannot say. A
                # folder she drew and a photograph are the same kind of
                # file; only she knows which she meant.
                elif how.startswith("icon"):
                    out = verbs.set_icon(into, name, raw,
                                         how[5:] if "-" in how else "")
                # A TYPEFACE SHE DOWNLOADED. Not her work and not
                # content — it is how the site is set — so it lands
                # beside the ones we ship. See verbs.add_typeface.
                elif how == "typeface":
                    out = verbs.add_typeface(name, raw)
                elif how == "video":
                    out = verbs.add_video(into, name, raw)
                elif how == "poster":
                    out = verbs.set_poster(into, name, raw)
                else:
                    out = verbs.add_image(into, name, raw)
            elif u.path == "/api/do":
                ask = json.loads(raw.decode("utf-8") or "{}")
                out = self.verb(ask)
            else:
                return self.oops(404, "cette adresse n'existe pas.")
        except verbs.Refused as exc:
            return self.oops(400, str(exc))
        except Exception as exc:                    # noqa: BLE001
            return self.oops(500, "{}: {}".format(type(exc).__name__, exc))

        # our own change, written down so the watcher does not report it
        # back to us as news a moment later
        STATE["mark"] = fingerprint()
        STATE["n"] += 1
        body = json.dumps({"did": out, "tree": model.tree(), "n": STATE["n"]},
                          ensure_ascii=False).encode("utf-8")
        self.send(200, body, "application/json; charset=utf-8")

    def verb(self, ask: dict):
        name = ask.get("verb")
        if name == "place":
            return verbs.place(ask["item"], ask["x"], ask["y"])
        if name == "new_project":
            # NOT ask.get("kind", …). The default here was "photos",
            # which is not one of the three kinds — so a request that
            # left it out was refused with "je ne connais pas ce genre
            # de projet", which names the wrong problem. A missing key
            # is a missing key, and it is said so. Same shape as
            # set_body's `body` below.
            if "kind" not in ask:
                raise verbs.Refused("il manque le genre de projet à créer.")
            return verbs.new_project(ask["into"], ask["name"], ask["kind"])
        if name == "new_bureau":
            return verbs.new_bureau(ask["into"], ask["name"],
                                    ask.get("display", "desk"))
        if name == "move":
            return verbs.move(ask["item"], ask["into"])
        if name == "throw_away":
            return verbs.throw_away(ask["item"])
        if name == "set_identity":
            return verbs.set_identity(ask["owner"], ask["studio"])
        if name == "set_typeface":
            return verbs.set_typeface(ask["which"])
        if name == "set_face":
            return verbs.set_face(ask["item"], ask["how"],
                                  ask.get("which", "folder"))
        if name == "set_alt":
            return verbs.set_alt(ask["item"], ask["name"], ask["text"])
        if name == "retitle":
            return verbs.retitle(ask["item"], ask.get("lang", "fr"), ask["title"])
        if name == "set_body":
            # NOT ask.get("body", ""). An absent key defaulted to the
            # empty string, so any request that forgot it — or spelled it
            # "text" — silently erased the paragraph it was meant to
            # change. Undo brings it back, but nothing said it had gone.
            # An empty body SENT on purpose is still allowed: clearing the
            # text is a thing she may want.
            if "body" not in ask:
                raise verbs.Refused("il manque le texte à écrire.")
            return verbs.set_body(ask["item"], ask.get("lang", "fr"), ask["body"])
        if name == "reorder":
            return verbs.reorder(ask["item"], ask["names"])
        if name == "place_shot":
            return verbs.place_shot(ask["item"], ask["name"], ask["left"],
                                    ask["top"], ask["width"])
        if name == "tidy_shots":
            return verbs.tidy_shots(ask["item"])
        if name == "remove_image":
            return verbs.remove_image(ask["item"], ask["name"])
        if name == "undo":
            return {"undid": verbs.undo()}
        raise verbs.Refused("cette action n'existe pas.")


def only_one() -> None:
    """Refuse to be the second panel on this repository.

    preview.sh hunts for a free port, so running it twice does not
    collide — it starts a SECOND panel, quietly, on the next port up.
    Two panels then write to the same content/ with a lock each holds
    alone, share a journal whose last line each believes is its own, and
    both reload a frame the other changed. None of that is ever wanted.

    An exclusive flock, so it is released by the kernel when this process
    dies however it dies — no stale lock file to explain to anybody.
    """
    verbs.STUDIO.mkdir(exist_ok=True)
    lock = verbs.STUDIO / "panel.lock"
    fh = open(lock, "w")
    try:
        fcntl.flock(fh, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        print("\n  Un panneau tourne déjà pour ce dossier.\n"
              "  Ferme-le (Ctrl-C dans sa fenêtre) avant d'en ouvrir un autre,\n"
              "  ou utilise celui qui est déjà ouvert.\n", file=sys.stderr)
        raise SystemExit(1)
    globals()["_lock_handle"] = fh          # held for the life of the process


def main() -> int:
    only_one()
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 1112
    STATE["site"] = sys.argv[2] if len(sys.argv) > 2 else "http://127.0.0.1:1111/"
    threading.Thread(target=watch, daemon=True).start()
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", port), Studio)
    srv.daemon_threads = True
    url = "http://127.0.0.1:{}/?t={}".format(port, TOKEN)
    print(url, flush=True)
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
