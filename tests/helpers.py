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
    """Every .html file in the repo, as paths relative to the root."""
    found = []
    for folder, dirs, files in os.walk(ROOT):
        dirs[:] = [d for d in dirs if not d.startswith(".")]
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
