#!/usr/bin/env python3
"""Make a looping GIF from photographs she picked.

    python3 tools/gif.py content/graphic-design/douze-regards/icon.gif \\
        content/graphic-design/douze-regards/01.jpg 02.jpg 03.jpg

    python3 tools/gif.py content/.../10-leger.gif \\
        content/.../10.gif --width 900

WHAT IT IS FOR. A dense piece of work — a twenty-page dossier, a PDF —
has nothing to show on a desk but a grey document symbol. A few of its
pages looping say more than any icon could, and the click still opens
the document. Drop the result in as `icon.gif` and the desk animates;
nothing else has to change, because an icon she names is served whole
rather than resized.

AND SECOND, SHRINKING ONE SHE ALREADY HAS — the form above with a
single `.gif` for input. `look.py` has been telling her a heavy GIF is
heavy and pointing here, which was advice nobody could take: this took
PHOTOGRAPHS and she had a finished GIF. See `shrink`.

WHY FFMPEG AND NOT PYTHON. Reading a JPEG is the hard part, not writing
a GIF, and there is no decoder in the standard library. ffmpeg is
already what kit.py draws with. It is NOT on her machine by default —
see `have_ffmpeg()`, which is what the panel asks before offering this
at all, so she is told rather than shown a failure.

TWO PASSES, WHICH IS NOT OPTIONAL. A GIF holds 256 colours. Letting
ffmpeg pick them frame by frame gives a different palette per frame and
the whole thing seethes. So: one pass to read every frame and choose
one palette for all of them, a second to write the file against it.
"""
from __future__ import annotations   # macOS ships 3.9

import argparse
import pathlib
import shutil
import subprocess
import sys
import tempfile

ROOT = pathlib.Path(__file__).resolve().parent.parent

# An icon is drawn about 180 wide, so this is still more than a retina
# screen asks for. It is 280 rather than the 360 the still thumbnails
# use because a GIF pays for every frame: the same four photographs
# came out at 210 KB wide and 131 KB here, for a picture nobody sees
# larger than a stamp. Frames are the bigger lever still — four is
# plenty, and the guide says so to her.
WIDTH = 280
DELAY = 0.7

# WHAT A PAGE DRAWS A PHOTOGRAPH AT, which is where a GIF among her
# photographs sits — `page.html` serves 900 at 1x. The icon width above
# is a stamp on a desk and far too small for one shown as work, so
# shrinking defaults here and an icon asks for 280 by name.
PAGE_WIDTH = 900


class Refused(Exception):
    """Something she can fix, said in a sentence."""


def have_ffmpeg() -> bool:
    """Is the one thing this needs installed?

    The panel asks this before offering to make a gif. Her supported
    path is Homebrew, GitHub Desktop and a double-click; ffmpeg is not
    part of it, so the honest answer when it is missing is to say so
    and offer the one line that fixes it.
    """
    return shutil.which("ffmpeg") is not None


def make(out: pathlib.Path, frames: list, width: int = WIDTH,
         delay: float = DELAY) -> pathlib.Path:
    """Write `out` as a looping GIF of `frames`, in the order given."""
    if not have_ffmpeg():
        raise Refused("ffmpeg n'est pas installé — c'est lui qui fabrique"
                      " le GIF. Dans le Terminal : brew install ffmpeg")
    if len(frames) < 2:
        raise Refused("il faut au moins deux images pour que ça bouge.")
    missing = [str(f) for f in frames if not pathlib.Path(f).is_file()]
    if missing:
        raise Refused("je ne trouve pas : " + ", ".join(missing))
    if delay <= 0:
        raise Refused("une image doit rester à l'écran un instant.")

    out.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="mybureau-gif-") as tmp:
        tmp = pathlib.Path(tmp)
        # ---- ONE SHAPE FOR EVERY FRAME, BEFORE ANYTHING IS CONCATENATED
        #
        # A GIF has one canvas and every frame fills it. The scale here
        # was `scale=280:-1`, which fixes the width and lets the height
        # follow the picture — so two photographs of different shapes
        # produced two different heights, and the concat demuxer, which
        # requires one size, answered:
        #
        #     Error while filtering: Internal bug, should not have happened
        #
        # That sentence, with an ffmpeg memory address in it, is what she
        # got for asking for a GIF of two photographs — the NORMAL case,
        # since photographs are rarely all one shape. The case that
        # covers this fed it two of her files that happened to match, so
        # it never saw it.
        #
        # THE FIRST IMAGE GIVES THE SHAPE. She names them in the order
        # they play, so the first is the one she chose to lead with, and
        # it is a rule that fits in a sentence of the guide. The others
        # are scaled to COVER that box and centre-cropped into it:
        #
        #   not padded — a letterbox needs a colour, and any colour is
        #   wrong on a desk that sits on one of her photographs
        #   not squashed — her work is not ours to distort
        #
        # Frames of one shape, which is what a dossier's pages are, go
        # through the crop untouched: it is a no-op when the aspect
        # already matches, so nothing about the common case changes.
        sized = []
        for i, f in enumerate(frames):
            src = pathlib.Path(f).resolve()
            dst = tmp / "{:03d}.png".format(i)
            if i == 0:
                box = "scale={}:-1:flags=lanczos".format(width)
            else:
                box = ("scale={w}:{h}:force_original_aspect_ratio=increase"
                       ":flags=lanczos,crop={w}:{h}".format(w=shape[0],
                                                            h=shape[1]))
            _run(["ffmpeg", "-hide_banner", "-loglevel", "error",
                  "-i", str(src), "-vf", box, "-y", str(dst)])
            if i == 0:
                shape = _png_shape(dst)
            sized.append(dst)
        frames = sized
        # The concat demuxer, because the image2 one wants a numbered
        # pattern and these are whatever she called them. Paths are
        # written absolute and quoted, so a space or an apostrophe in a
        # folder name does not end the argument early.
        listing = tmp / "frames.txt"
        lines = []
        for f in frames:
            p = pathlib.Path(f).resolve()
            lines.append("file '{}'".format(str(p).replace("'", r"'\''")))
            lines.append("duration {}".format(delay))
        # concat repeats the last entry's file without its duration
        # unless it is named twice; without this the final frame
        # flashes past and the loop stutters at the seam.
        last = pathlib.Path(frames[-1]).resolve()
        lines.append("file '{}'".format(str(last).replace("'", r"'\''")))
        listing.write_text("\n".join(lines) + "\n", encoding="utf-8")

        # NO SCALING LEFT TO DO: every frame is already the box, which
        # is what makes the concat above legal. Resizing here as well
        # would be a second resample of a picture that has had one.
        palette = tmp / "palette.png"

        _run(["ffmpeg", "-hide_banner", "-loglevel", "error",
              "-f", "concat", "-safe", "0", "-i", str(listing),
              "-vf", "palettegen=stats_mode=diff",
              "-y", str(palette)])

        _run(["ffmpeg", "-hide_banner", "-loglevel", "error",
              "-f", "concat", "-safe", "0", "-i", str(listing),
              "-i", str(palette),
              "-lavfi", "[0:v][1:v] paletteuse=dither=bayer",
              "-loop", "0",            # 0 means forever
              "-y", str(out)])

    if not out.is_file() or out.stat().st_size == 0:
        raise Refused("le GIF n'a pas été écrit.")
    return out


def shrink(out: pathlib.Path, src: pathlib.Path, width: int = PAGE_WIDTH,
           fps: "float | None" = None) -> pathlib.Path:
    """Write `out` as a lighter copy of the GIF `src`.

    WHY THIS EXISTS. `look.py` says a heavy GIF is heavy and pointed at
    this tool — "fewer frames or a smaller one, tools/gif.py --width
    makes one" — which neither she nor Bernardo could act on, because
    `make` takes photographs and the thing in her hand is a finished
    GIF. Hers is the case: 34.9 MB, 31 frames at 3200x2300, full
    resolution every frame. It is also the ONLY oversized file on her
    site a visitor downloads, because a GIF is served whole so it keeps
    moving while `prune.py` strips every other original.

    THE SOURCE GOES IN AS A VIDEO STREAM, NOT AS FRAMES. Exploding it
    to PNGs and handing them to `make` would share more code and LOSE
    THE TIMING: `make` gives every frame one `delay`, while a GIF
    carries its own delay per frame. ffmpeg reading the GIF keeps them,
    so a lighter copy plays at the speed she drew it.

    Two passes, for the reason the module gives: one palette for the
    whole animation, or it seethes.

    FRAMES ARE THE BIGGER LEVER and `fps` is hers to ask for rather
    than ours to apply — dropping frames changes the animation, where
    scaling it does not. Her 31 frames at 900 wide come to 5.4 MB with
    every one of them kept.

    WRITTEN ASIDE AND MOVED IN. The result is checked before it lands:
    a copy that grew, or one that came back without the loop block, is
    refused rather than written over whatever `out` was.
    """
    if not have_ffmpeg():
        raise Refused("ffmpeg n'est pas installé — c'est lui qui fabrique"
                      " le GIF. Dans le Terminal : brew install ffmpeg")
    src = pathlib.Path(src)
    out = pathlib.Path(out)
    if not src.is_file():
        raise Refused("je ne trouve pas : {}".format(src))
    if _gif_shape(src) == (0, 0):
        raise Refused("ce n'est pas un GIF — pour fabriquer un GIF à partir"
                      " de photographies, donne-les toutes.")
    # READING AND WRITING ONE FILE AT ONCE gives ffmpeg a truncated
    # source and her only copy for the result.
    if src.resolve() == out.resolve():
        raise Refused("donne un autre nom pour la copie allégée —"
                      " celle-ci écraserait l'originale pendant la lecture.")
    if width < 1:
        raise Refused("une largeur est un nombre de pixels.")
    if fps is not None and fps <= 0:
        raise Refused("une animation a besoin d'au moins une image"
                      " par seconde.")

    out.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="mybureau-gif-") as tmp:
        tmp = pathlib.Path(tmp)
        palette = tmp / "palette.png"
        landed = tmp / "out.gif"
        chain = "scale={}:-1:flags=lanczos".format(width)
        if fps is not None:
            chain = "fps={},".format(fps) + chain
        _run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-i", str(src),
              "-vf", chain + ",palettegen=stats_mode=diff", "-y", str(palette)])
        _run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-i", str(src),
              "-i", str(palette),
              "-lavfi", "[0:v]" + chain + "[x];[x][1:v]paletteuse=dither=bayer",
              # 0 MEANS FOREVER, and TAKING IT OUT CHANGES NOTHING
              # OBSERVABLE — measured, not assumed: ffmpeg's gif muxer
              # already writes NETSCAPE2.0 with a count of 0 when
              # nothing says otherwise. It stays because `-loop -1`
              # writes no block at all, so this is the line that says
              # which of the two we meant; the guard below is what
              # actually catches it.
              "-loop", "0",
              "-y", str(landed)])
        if not landed.is_file() or landed.stat().st_size == 0:
            raise Refused("le GIF n'a pas été écrit.")
        # THE WHOLE POINT, ASSERTED. The module exists partly because a
        # converter hands back a GIF that plays once without saying so.
        if not loops(landed):
            raise Refused("la copie ne tourne pas en boucle — elle"
                          " jouerait une fois puis s'arrêterait.")
        if landed.stat().st_size >= src.stat().st_size:
            raise Refused(
                "la copie est plus lourde que l'originale"
                " ({:.1f} Mo contre {:.1f} Mo) : demande une largeur plus"
                " petite que {}.".format(landed.stat().st_size / 1048576,
                                         src.stat().st_size / 1048576,
                                         _gif_shape(src)[0]))
        shutil.move(str(landed), str(out))
    return out


def _gif_shape(f: pathlib.Path) -> tuple:
    """(width, height) from a GIF's screen descriptor — little-endian,
    unlike every other header here, which is a fact about GIF."""
    d = f.read_bytes()[:10]
    if d[:3] != b"GIF":
        return (0, 0)
    return (int.from_bytes(d[6:8], "little"),
            int.from_bytes(d[8:10], "little"))


def _png_shape(f: pathlib.Path) -> tuple:
    """(width, height) out of a PNG's own header.

    Three lines instead of a dependency. `ffprobe` would answer this
    too, but `have_ffmpeg` promises ffmpeg and nothing else — and a
    tool that checks for one binary and then calls another is how a
    machine that passed the check fails anyway.
    """
    head = f.read_bytes()[:24]
    if head[:8] != b"\x89PNG\r\n\x1a\n" or head[12:16] != b"IHDR":
        raise Refused("je n'ai pas pu mesurer la première image.")
    return (int.from_bytes(head[16:20], "big"),
            int.from_bytes(head[20:24], "big"))


def _run(args: list) -> None:
    done = subprocess.run(args, capture_output=True, text=True)
    if done.returncode != 0:
        raise Refused("ffmpeg a refusé : " + done.stderr.strip()[-300:])


def loops(path: pathlib.Path) -> bool:
    """Does this GIF carry the block that makes it repeat?

    The NETSCAPE2.0 application extension is the whole of what says
    "play again". A GIF written without it animates once and stops,
    which on a desk looks like a still that twitched when the page
    loaded.
    """
    return b"NETSCAPE2.0" in path.read_bytes()[:4096]


def main() -> int:
    ap = argparse.ArgumentParser(
        description=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("out", help="the .gif to write")
    ap.add_argument("frames", nargs="+",
                    help="the images, in order — or ONE .gif to make lighter")
    # NO DEFAULT HERE, because the right one depends on which job this
    # is: 280 is a stamp on a desk, 900 is what a page draws a
    # photograph at. Resolved per branch below rather than picking one
    # and being wrong half the time.
    ap.add_argument("--width", type=int, default=None,
                    help="pixels wide (icon {}, page {})".format(
                        WIDTH, PAGE_WIDTH))
    ap.add_argument("--delay", type=float, default=DELAY,
                    help="seconds each image stays up — making one only")
    ap.add_argument("--fps", type=float, default=None,
                    help="images per second — making lighter only, and the"
                         " bigger lever of the two")
    a = ap.parse_args()

    # ONE `.gif` IN IS THE OTHER JOB, and it is chosen by what she
    # passed rather than by a flag she has to know about: handing this
    # a finished GIF and meaning "assemble photographs" is not
    # something anybody means.
    src = pathlib.Path(a.frames[0])
    lighter = len(a.frames) == 1 and src.suffix.lower() == ".gif"
    try:
        if lighter:
            before = src.stat().st_size if src.is_file() else 0
            out = shrink(pathlib.Path(a.out), src,
                         a.width if a.width is not None else PAGE_WIDTH, a.fps)
        else:
            if a.fps is not None:
                raise Refused("--fps n'allège qu'un GIF existant ; pour des"
                              " photographies, c'est --delay.")
            out = make(pathlib.Path(a.out), a.frames,
                       a.width if a.width is not None else WIDTH, a.delay)
    except Refused as exc:
        print("\n  {}\n".format(exc), file=sys.stderr)
        return 1
    # THE SHAPE IS IN THE LINE, because it is a decision the tool made
    # for her: the first image chose it and the others were cropped to
    # it. Reading 280x187 back is how she knows which one led.
    w, h = _gif_shape(out)
    if lighter:
        # BOTH WEIGHTS, because the whole reason she ran this is the
        # first number and the only proof it worked is the second.
        print("\n  {} — {}x{}, {:.1f} Mo (l'originale : {:.1f} Mo), {}\n".format(
            a.out, w, h, out.stat().st_size / 1048576, before / 1048576,
            "en boucle" if loops(out) else "SANS BOUCLE"))
    else:
        print("\n  {} — {} images, {}x{}, {:.0f} KB, {}\n".format(
            a.out, len(a.frames), w, h, out.stat().st_size / 1024,
            "en boucle" if loops(out) else "SANS BOUCLE"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
