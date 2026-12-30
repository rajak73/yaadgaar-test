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
