"""Shared helpers for the tests. Standard library only. No network."""

import os
import re
import sys
from html.parser import HTMLParser

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TOOLS = os.path.join(ROOT, "tools")
if TOOLS not in sys.path:
    sys.path.insert(0, TOOLS)

VOID_TAGS = {
    "area", "base", "br", "col", "embed", "hr", "img", "input", "link",
    "meta", "param", "source", "track", "wbr",
}
BLOCK_TAGS = {
    "address", "article", "aside", "blockquote", "br", "dd", "details", "div",
    "dl", "dt", "footer", "h1", "h2", "h3", "h4", "h5", "h6", "header", "li",
    "main", "nav", "ol", "p", "section", "summary", "table", "td", "th", "tr",
    "ul",
}
HIDDEN_TAGS = {"script", "style", "noscript", "template", "title"}


def read(*parts):
    with open(os.path.join(ROOT, *parts), encoding="utf-8") as handle:
        return handle.read()


def squash(text):
    """Collapse every run of white space to one space."""
    return re.sub(r"\s+", " ", text).strip()


class PageText(HTMLParser):
    """Collect the text a reader sees.

    skip_class: leave out every element that carries this class (used to read
    one language at a time). An element with data-cfg or data-count is filled
    from config.js in the browser, so here it becomes the token {}.
    """

    def __init__(self, skip_class=None):
        super().__init__(convert_charrefs=True)
        self.skip_class = skip_class
        self.modes = []
        self.parts = []

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag in BLOCK_TAGS:
            self.parts.append(" ")
        if tag in VOID_TAGS:
            return
        classes = (attrs.get("class") or "").split()
        if tag in HIDDEN_TAGS or (self.skip_class and self.skip_class in classes):
            self.modes.append("skip")
        elif "data-cfg" in attrs or "data-count" in attrs:
            if "skip" not in self.modes and "token" not in self.modes:
                self.parts.append("{}")
            self.modes.append("token")
        else:
            self.modes.append("text")

    def handle_endtag(self, tag):
        if tag in VOID_TAGS:
            return
        if self.modes:
            self.modes.pop()
        if tag in BLOCK_TAGS:
            self.parts.append(" ")

    def handle_data(self, data):
        if "skip" in self.modes or "token" in self.modes:
            return
        self.parts.append(data)


def page_text(html, skip_class=None):
    parser = PageText(skip_class=skip_class)
    parser.feed(html)
    parser.close()
    return squash("".join(parser.parts))


class TagList(HTMLParser):
    """List every start tag with its attributes, in page order."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.tags = []

    def handle_starttag(self, tag, attrs):
        self.tags.append((tag, dict(attrs)))


def tags(html):
    parser = TagList()
    parser.feed(html)
    parser.close()
    return parser.tags


def html_pages():
    """Every .html file in the repo, as paths relative to the root. Pages the tools made for one
    pack or one order (orders/, renders/) are not in the repo and are left out."""
    found = []
    for folder, dirs, files in os.walk(ROOT):
        dirs[:] = [d for d in dirs if not d.startswith(".") and d not in ("orders", "renders")]
        for name in files:
            if name.endswith(".html"):
                found.append(os.path.relpath(os.path.join(folder, name), ROOT))
    return sorted(found)


# ---------------------------------------------------------------------------
# Helpers for the voice, film and delete tests. Made-up families only.
# ---------------------------------------------------------------------------
def need_ffmpeg(test):
    """Skip a sound or film test where ffmpeg is not installed. On the CI
    runner KIT_REQUIRE_FFMPEG is set, so a missing ffmpeg fails there."""
    import shutil
    missing = [name for name in ("ffmpeg", "ffprobe") if not shutil.which(name)]
    if not missing:
        return
    message = "%s not installed here: this sound or film test did not run" % " and ".join(missing)
    if os.environ.get("KIT_REQUIRE_FFMPEG"):
        test.fail(message)
    test.skipTest(message)


def make_order_folder(test, family="anniversary", lead="7"):
    """A throwaway work folder holding <base>/work/<lead>/ with order.json,
    script.json and script.txt for one made-up family. Returns (base, order folder).

    The folder is under the system's temporary folder and is removed when the
    test ends. It is not named "orders" on purpose: see the ignore trap in the README.
    """
    import json
    import shutil
    import tempfile

    import script_writer

    base = tempfile.mkdtemp(prefix="kit_test_")
    test.addCleanup(shutil.rmtree, base, ignore_errors=True)
    order_dir = os.path.join(base, "work", str(lead))
    os.makedirs(order_dir)
    order = script_writer.load_order(os.path.join(script_writer.MADE_UP_ORDERS, family + ".json"))
    reply = script_writer.load_reply_file(os.path.join(script_writer.MADE_UP_REPLIES, family + ".json"))
    limit = script_writer.word_limit(script_writer.load_settings(), order["seconds"])
    result = script_writer.check_script(order, reply, limit)
    result.update(source="saved-reply", model="", calls=0, usage={"input_tokens": 0, "output_tokens": 0},
                  order_id=str(lead))
    script_writer.save(result, "made-up text", order_dir)
    with open(os.path.join(script_writer.MADE_UP_ORDERS, family + ".json"), encoding="utf-8") as handle:
        raw = json.load(handle)
    raw["order_id"] = str(lead)
    with open(os.path.join(order_dir, "order.json"), "w", encoding="utf-8") as handle:
        json.dump(raw, handle, ensure_ascii=False, indent=1)
    return base, order_dir


def add_voice_text(order_dir, family):
    """Put the made-up voice text of one family into an order folder, through the tool's own checks."""
    import voice
    import voice_text
    record = voice.load_script(order_dir)
    lines = voice.split_lines(record["script"], voice.load_settings()["min_words_per_line"])
    reply = voice_text.load_reply_file(os.path.join(ROOT, "made_up", "voice_replies", family + ".json"))
    result = voice_text.check_voice_text(record, lines, reply)
    result.update(source="saved-reply", model="", calls=0, usage={"input_tokens": 0, "output_tokens": 0})
    return voice_text.save(result, order_dir)


def grab_frame(path, seconds, threads=2):
    """One frame of a film as (width, height, RGB bytes), read with one short ffmpeg run."""
    import kitmedia
    facts = kitmedia.stream_of(kitmedia.probe(path), "video")
    done = kitmedia.run(
        kitmedia.ffmpeg_base(threads) + ["-i", path, "-ss", "%.3f" % seconds, "-frames:v", "1",
                                         "-f", "rawvideo", "-pix_fmt", "rgb24", "-"],
        "reading one frame", timeout=120)
    width, height = facts["width"], facts["height"]
    if len(done.stdout) != width * height * 3:
        raise AssertionError("no frame at %.2f seconds in %s" % (seconds, path))
    return width, height, done.stdout


def row_brightness(frame, row, left=0, right=None):
    """Mean brightness (0 to 255) of one row of a frame from grab_frame()."""
    width, _, data = frame
    right = width if right is None else right
    piece = data[3 * (row * width + left):3 * (row * width + right)]
    return sum(piece) / float(len(piece))


def tone_level(frames, hertz, start, seconds, rate=48000):
    """How loud one pitch is in a stretch of kit-form sound: about the sine's
    amplitude, from 0 to 1. A plain Goertzel sum, so the tests need no package."""
    import array
    import math
    samples = array.array("h")
    first = int(start * rate)
    samples.frombytes(frames[2 * first:2 * (first + int(seconds * rate))])
    if sys.byteorder == "big":
        samples.byteswap()
    if not samples:
        return 0.0
    turn = 2.0 * math.pi * hertz / rate
    coeff = 2.0 * math.cos(turn)
    before = before2 = 0.0
    for value in samples:
        now = value + coeff * before - before2
        before2, before = before, now
    power = before * before + before2 * before2 - coeff * before * before2
    return 2.0 * math.sqrt(max(0.0, power)) / (len(samples) * 32767.0)


def make_film_order(test, lead="7", photos=None, music_hertz=150.0, voice_message_hertz=1200.0,
                    script="Namaste Papa aur Mummy, yeh film aapke liye hai.", tone_seconds_per_character=0.04):
    """A throwaway made-up order ready for the film maker: a short checked script, a beep
    for a narration, small flat-colour pictures, a tone for music and a tone standing in
    for the buyer's voice message. Returns (base, order folder). Removed when the test ends."""
    import json
    import shutil
    import tempfile

    import kitmedia
    import kitpng
    import voice

    base = tempfile.mkdtemp(prefix="kit_test_")
    test.addCleanup(shutil.rmtree, base, ignore_errors=True)
    order_dir = os.path.join(base, "work", str(lead))
    os.makedirs(os.path.join(order_dir, "photos"))
    record = {"order_id": str(lead), "status": "ready", "ai_assisted": True, "seconds": 60,
              "script": script, "names": [], "gaps": []}
    with open(os.path.join(order_dir, "script.json"), "w", encoding="utf-8") as handle:
        json.dump(record, handle)
    settings = voice.load_settings()
    settings["providers"]["tone"]["seconds_per_character"] = tone_seconds_per_character
    voice.make_narration(order_dir, voice.make_provider(settings, "tone"), settings, "Test Person", config={})
    if photos is None:
        photos = [("01.png", 320, 180, (200, 150, 100)), ("02.png", 320, 180, (90, 160, 210)),
                  ("03.png", 120, 180, (150, 200, 120))]
    for name, width, height, colour in photos:
        kitpng.Canvas(width, height, tuple(colour) + (255,)).save(os.path.join(order_dir, "photos", name))
    film_file = {}
    if music_hertz:
        kitmedia.write_wav(os.path.join(order_dir, "made_up_music.wav"),
                           kitmedia.tone_frames(3.0, hertz=music_hertz, level=0.2))
        film_file.update(music="made_up_music.wav", music_licence_checked_by="Test Person")
    if voice_message_hertz:
        kitmedia.write_wav(os.path.join(order_dir, "made_up_voice_message.wav"),
                           kitmedia.tone_frames(0.8, hertz=voice_message_hertz, level=0.2))
        film_file.update(voice_message="made_up_voice_message.wav")
    with open(os.path.join(order_dir, "film.json"), "w", encoding="utf-8") as handle:
        json.dump(film_file, handle)
    return base, order_dir
