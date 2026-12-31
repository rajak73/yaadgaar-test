#!/usr/bin/env python3
"""Fail if any page carries a testimonial or review section. Standard library only.

WHY
The service is new. It has no customer reviews, and the team has promised
never to write any. A page that shows reviews, star ratings or quoted praise
would be a lie to a buyer. This check runs in CI and in the tests, so such a
section cannot come back by accident.

USE
    python3 tools/check_pages.py              every page in the repo
    python3 tools/check_pages.py index.html   named files only
    exit 0: nothing found.  exit 1: something found.  exit 2: no page to check.

WHAT IT READS
Every .html file, and every .js file except config.js (config.js holds the
values a person fills in). Folders that start with a dot, and the folders
orders, renders and __pycache__, are left out.

WHAT FAILS
  label       an id, class, name, data- value or #link that names reviews,
              testimonials, ratings or stars (id="reviews")
  heading     a heading, FAQ question, link, button, form label or aria-label
              that names them ("What our customers say")
  quote       <blockquote>, <q> or <cite>: quoted words set out on a page
  rating      star symbols, "4.8/5", "5 stars", "rated 4.8"
  claim       a sentence about customer reviews or testimonials that is not
              one of the honest lines below
  structured  schema.org Review or AggregateRating markup, also in JSON-LD
  widget      a file loaded from a review-widget service
  script      a script or style block that names them
A section inside an HTML comment fails too: delete it, do not hide it.

WHAT IS ALLOWED
  "We have no customer reviews yet."  /  "Abhi koi customer review nahi hai."
  "DRAFT: a lawyer must review this before it goes live"
  The word "preview", and "review" used as a verb in an ordinary sentence
  ("A person reviews every script").
  A heading must not use the word at all, even as a verb: reword it. The one
  exception is a heading that says the honest line ("Why are there no reviews?").

If real buyers have written real reviews and the team decides to show them,
change this rule on purpose, in a commit that says so. Do not work around it.
"""

import os
import re
import sys
from html.parser import HTMLParser

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SKIP_DIRS = {"orders", "renders", "__pycache__", "node_modules"}
CONFIG_FILE = "config.js"

VOID_TAGS = {
    "area", "base", "br", "col", "embed", "hr", "img", "input", "link",
    "meta", "param", "source", "track", "wbr",
}
BLOCK_TAGS = {
    "address", "article", "aside", "blockquote", "body", "br", "dd", "details",
    "div", "dl", "dt", "figcaption", "figure", "footer", "form", "h1", "h2",
    "h3", "h4", "h5", "h6", "head", "header", "hr", "html", "li", "main",
    "nav", "ol", "p", "section", "summary", "table", "td", "th", "title", "tr",
    "ul",
}
# Elements whose own text works as a title for what follows.
HEADING_TAGS = {
    "h1", "h2", "h3", "h4", "h5", "h6", "summary", "legend", "caption",
    "figcaption", "a", "button", "label",
}
QUOTE_TAGS = {"blockquote", "q", "cite"}
LABEL_ATTRS = {"id", "class", "name", "for", "aria-labelledby", "aria-describedby", "aria-controls"}
TITLE_ATTRS = {"aria-label", "title"}
TEXT_ATTRS = {"alt", "content", "placeholder", "value"}

# --- labels: id, class and friends -----------------------------------------
LABEL_EXACT = {"rating", "ratings", "rated", "star", "stars"}
LABEL_JOINED = (
    "testimonial", "socialproof", "starrating", "customerssay", "clientssay",
    "familiessay", "whattheysay", "whatpeoplesay", "happycustomers",
    "happyfamilies", "happyclients", "successstories", "customerstories",
    "walloflove", "aggregaterating", "trustpilot",
)

# --- headings ---------------------------------------------------------------
HEADING_PATTERNS = [re.compile(p, re.I) for p in (
    r"\btestimonials?\b",
    r"(?<![a-z])reviews?(?:ed|er|ers)?(?![a-z])",
    r"\bratings?\b",
    r"\brated\b",
    r"\bwhat (?:our |the |real )?(?:customers|clients|families|buyers|people|users|they|parents) (?:say|said|are saying|think)",
    r"\b(?:happy|satisfied|delighted) (?:customers|clients|families|buyers|parents)\b",
    r"\b(?:customer|client|family|buyer|success) stories\b",
    r"\bwall of love\b",
    r"\bloved by\b",
    r"\btrusted by\b",
    r"\bsocial proof\b",
    r"\bkind words\b",
    r"\bfeedback from\b",
    # Hinglish, best effort. A native speaker should add what is missing.
    r"\b(?:log|logon|grahak|grahakon|customers?|parivar|parivaron|families) (?:ne )?kya (?:kehte|kaha|bolte|keh rahe)",
    r"\b(?:grahak|grahakon|customers?|parivaron|logon) (?:ki|ke|ka) (?:rai|raay|ray|raaye|shabd|tareef|anubhav)\b",
    r"\btareef\b",
    # Hindi, best effort.
    r"समीक्षा", r"प्रशंसापत्र", r"रिव्यू", r"रेटिंग", r"तारीफ़?",
    r"(?:लोग|ग्राहक|परिवार)\S*\s+क्या कहते", r"ग्राहक.{0,14}(?:राय|अनुभव)",
)]

# --- sentences in the body text ----------------------------------------------
RATING_PATTERNS = [re.compile(p, re.I) for p in (
    r"[★☆⭐✩✪✭✮✯🌟]",
    r"(?<![\d/.])[0-5](?:\.\d)?\s*/\s*5(?![\d.]|\s*/)",
    r"\b[0-5](?:\.\d)?\s+out of\s+(?:5|five)\b",
    r"\b(?:[1-5](?:\.\d)?|one|two|three|four|five)[- ]stars?\b",
    r"\b(?:rated|rating of|rating:)\s*[0-5]\b",
)]
CLAIM_PATTERNS = [re.compile(p, re.I) for p in (
    r"\btestimonials?\b",
    r"\b(?:customer|client|buyer|user|google|verified|family|families|parent)s?['’]?\s+reviews?\b",
    r"\breviews?\s+(?:from|by)\s+(?:our\s+|real\s+)?(?:customers|clients|buyers|families|users|parents)\b",
    r"\b(?:read|see|check|all)\s+(?:our|the|all)\s+reviews\b",
    r"\b\d[\d,.]*\+?\s+reviews\b",
    r"\bwhat (?:our |the |real )?(?:customers|clients|families|buyers) (?:say|said|are saying)\b",
    r"\b(?:happy|satisfied|delighted) (?:customers|clients|families|buyers)\b",
    r"\b(?:customers?|grahak|grahakon) (?:ka |ke |ki )?(?:reviews?|rai|raay)\b",
    r"समीक्षा", r"प्रशंसापत्र", r"रिव्यू", r"रेटिंग",
)]
HONEST_PATTERNS = [re.compile(p, re.I) for p in (
    r"\bno (?:customer |buyer |user )?(?:reviews?|testimonials?|ratings?)\b",
    r"\bkoi (?:bhi )?(?:customer |grahak )?(?:review|testimonial|rating)s? (?:nahi|nahin)\b",
    r"\b(?:reviews?|testimonials?|ratings?) (?:abhi )?(?:nahi|nahin) (?:hai|hain)\b",
    r"\b(?:do not|don't|never|will not|won't) (?:write|invent|make up|buy|fake|show|use|have)\b[^.]{0,40}\b(?:reviews?|testimonials?)\b",
    r"कोई .{0,20}(?:रिव्यू|समीक्षा) नहीं",
)]

# --- structured data --------------------------------------------------------
ITEMTYPE = re.compile(r"schema\.org/(?:Review|AggregateRating|Rating|EndorsementRating)\b", re.I)
ITEMPROPS = {
    "review", "reviews", "reviewrating", "aggregaterating", "ratingvalue",
    "reviewcount", "ratingcount", "bestrating", "worstrating", "reviewbody",
}
JSON_LD = re.compile(
    r'"@type"\s*:\s*\[?\s*"(?:Review|AggregateRating|Rating)"'
    r'|"(?:aggregateRating|review|reviewRating|ratingValue|reviewCount)"\s*:', re.I)

# --- review-widget services ---------------------------------------------------
WIDGET_HOSTS = (
    "trustpilot", "elfsight", "judge.me", "yotpo", "stamped.io", "loox.io",
    "okendo", "reviews.io", "feefo", "bazaarvoice", "trustindex",
    "testimonial.to", "senja.io", "birdeye", "embedsocial", "tagembed",
    "famewall", "shapo.io", "trustmary", "endorsal", "sitejabber",
    "writereview", "g.page/r/",
)

# --- words inside scripts and styles -----------------------------------------
# "preview" never counts: the lookbehind skips a "review" that follows a p.
CODE_WORDS = re.compile(
    r"testimonial|(?<![p])review|\b(?:star[-_ ]?ratings?|ratings?)\b"
    r"|aggregateRating|ratingValue|reviewCount|[★☆⭐]", re.I)
# A title is short. Longer text caught by an unclosed tag is body text.
HEADING_MAX_CHARS = 300


class Problem:
    """One thing found on one line of one file."""

    def __init__(self, path, line, kind, message):
        self.path, self.line, self.kind, self.message = path, line, kind, message

    def key(self):
        return (self.path, self.line, self.kind, self.message)

    def __str__(self):
        return "%s:%d: %s: %s" % (self.path, self.line, self.kind, self.message)

    __repr__ = __str__


def squash(text):
    return re.sub(r"\s+", " ", text).strip()


def short(text, limit=70):
    text = squash(text)
    return text if len(text) <= limit else text[:limit - 3] + "..."


def label_tokens(value):
    """Words of an id or class: 'customerReviews-box' -> customer, reviews, box."""
    value = re.sub(r"([a-z0-9])([A-Z])", r"\1 \2", value)
    return [t for t in re.split(r"[^A-Za-z]+", value.lower()) if t]


def label_hit(value):
    """The part of an id, class or name that names reviews, or ''."""
    tokens = label_tokens(value)
    for token in tokens:
        if token in LABEL_EXACT or "testimon" in token:
            return token
        if "review" in token and "preview" not in token:
            return token
    joined = "".join(tokens)
    for word in LABEL_JOINED:
        if word in joined:
            return word
    return ""


def heading_hit(text):
    """The words of a title that name reviews, or ''. The honest line itself
    ("Why are there no reviews?") is allowed; anything left after it is not."""
    for pattern in HONEST_PATTERNS:
        text = pattern.sub(" ", text)
    for pattern in HEADING_PATTERNS:
        found = pattern.search(text)
        if found:
            return found.group(0)
    return ""


def sentences(text):
    return [s for s in re.split(r"(?<=[.!?।])\s+", squash(text)) if s]


def sentence_problems(text):
    """(kind, sentence) for each sentence that shows a rating or claims reviews."""
    found = []
    for sentence in sentences(text):
        if any(p.search(sentence) for p in RATING_PATTERNS):
            found.append(("rating", sentence))
        elif any(p.search(sentence) for p in CLAIM_PATTERNS):
            if not any(p.search(sentence) for p in HONEST_PATTERNS):
                found.append(("claim", sentence))
    return found


def widget_hit(text):
    low = text.lower()
    for host in WIDGET_HOSTS:
        if host in low:
            return host
    return ""


def strip_js_comments(text):
    """Blank out /* */ and // comments, keeping the line count. '://' is kept."""
    text = re.sub(r"/\*.*?\*/", lambda m: re.sub(r"[^\n]", " ", m.group(0)), text, flags=re.S)
    return re.sub(r"(?<![:\"'\\])//[^\n]*", "", text)


def code_problems(text, path, first_line, what):
    """Problems inside a script or a style block."""
    found = []
    for number, line in enumerate(text.split("\n")):
        host = widget_hit(line)
        if host:
            found.append(Problem(path, first_line + number, "widget",
                                 "%s names a review-widget service (%s)" % (what, host)))
    for number, line in enumerate(strip_js_comments(text).split("\n")):
        if CODE_WORDS.search(line):
            found.append(Problem(path, first_line + number, "script",
                                 "%s names reviews or ratings: %s" % (what, short(line.strip()))))
    return found


class PageChecker(HTMLParser):
    """Walk one page and collect problems."""

    def __init__(self, path, first_line=1, note=""):
        super().__init__(convert_charrefs=True)
        self.path = path
        self.first_line = first_line
        self.note = note
        self.problems = []
        self.captures = []      # open heading-like elements: [tag, line, [text]]
        self.code = None        # open <script> or <style>: [tag, kind, line, [text]]
        self.text = []          # body text since the last block boundary
        self.text_line = None

    # -- helpers ---------------------------------------------------------------
    def line(self):
        return self.first_line + self.getpos()[0] - 1

    def add(self, line, kind, message):
        self.problems.append(Problem(self.path, line, kind, message + self.note))

    def flush(self):
        if self.text:
            for kind, sentence in sentence_problems("".join(self.text)):
                if kind == "rating":
                    self.add(self.text_line, kind, "a star or rating figure: \"%s\"" % short(sentence))
                else:
                    self.add(self.text_line, kind,
                             "a sentence about reviews that is not one of the honest lines: \"%s\"" % short(sentence))
        self.text, self.text_line = [], None

    # -- parser callbacks --------------------------------------------------------
    def handle_starttag(self, tag, attrs):
        line = self.line()
        if tag in BLOCK_TAGS:
            self.flush()
        if tag in QUOTE_TAGS:
            self.add(line, "quote", "<%s>: quoted words set out on a page read as a testimonial" % tag)
        for name, value in attrs:
            value = value or ""
            self.check_attr(tag, name, value, line)
        attrs = dict(attrs)
        if tag in ("script", "style"):
            kind = (attrs.get("type") or "").lower()
            self.code = [tag, kind, line, []]
            return
        if tag in HEADING_TAGS:
            self.captures.append([tag, line, []])

    def handle_startendtag(self, tag, attrs):
        self.handle_starttag(tag, attrs)
        if tag not in VOID_TAGS:
            self.handle_endtag(tag)

    def check_attr(self, tag, name, value, line):
        shown = "%s=\"%s\"" % (name, short(value, 50))
        if name in LABEL_ATTRS or name.startswith("data-") or (name == "href" and value.startswith("#")):
            hit = label_hit(value) or (label_hit(name[5:]) if name.startswith("data-") else "")
            if hit:
                self.add(line, "label", "<%s %s> is labelled as reviews or ratings (%s)" % (tag, shown, hit))
        if name in TITLE_ATTRS:
            hit = heading_hit(value)
            if hit:
                self.add(line, "heading", "<%s %s> names reviews or testimonials (%s)" % (tag, shown, hit))
        if name in TEXT_ATTRS or name in TITLE_ATTRS:
            for kind, sentence in sentence_problems(value):
                self.add(line, kind, "<%s %s> shows a rating or claims reviews" % (tag, shown))
        if name in ("itemtype", "typeof", "vocab") and ITEMTYPE.search(value):
            self.add(line, "structured", "<%s %s> is review markup" % (tag, shown))
        if name in ("itemprop", "property"):
            words = {w.split(":")[-1].lower() for w in value.split()}
            if words & ITEMPROPS:
                self.add(line, "structured", "<%s %s> is review markup" % (tag, shown))
        host = widget_hit(value)
        if host:
            self.add(line, "widget", "<%s %s> loads a review-widget service (%s)" % (tag, shown, host))

    def handle_endtag(self, tag):
        if self.code and tag == self.code[0]:
            self.close_code()
            return
        for index in range(len(self.captures) - 1, -1, -1):
            if self.captures[index][0] == tag:
                for name, line, parts in self.captures[index:]:
                    self.close_capture(name, line, parts)
                del self.captures[index:]
                break
        if tag in BLOCK_TAGS:
            self.flush()

    def close_capture(self, tag, line, parts):
        text = squash("".join(parts))
        hit = heading_hit(text) if len(text) <= HEADING_MAX_CHARS else ""
        if hit:
            self.add(line, "heading", "<%s> names reviews or testimonials: \"%s\"" % (tag, short(text)))

    def close_code(self):
        tag, kind, line, parts = self.code
        self.code = None
        text = "".join(parts)
        if tag == "script" and "json" in kind:
            if JSON_LD.search(text):
                self.add(line, "structured", "a JSON-LD block carries review or rating data")
            host = widget_hit(text)
            if host:
                self.add(line, "widget", "a data block names a review-widget service (%s)" % host)
            return
        for problem in code_problems(text, self.path, line, "a <%s> block" % tag):
            self.add(problem.line, problem.kind, problem.message)

    def handle_data(self, data):
        if self.code:
            self.code[3].append(data)
            return
        for capture in self.captures:
            capture[2].append(data)
        if data.strip() and self.text_line is None:
            self.text_line = self.line()
        self.text.append(data)

    def handle_comment(self, data):
        if not re.search(r"<\s*[A-Za-z]", data):
            return
        inner = PageChecker(self.path, first_line=self.line(),
                            note=" (inside an HTML comment: delete it, do not hide it)")
        inner.feed(data)
        inner.close()
        inner.finish()
        self.problems.extend(inner.problems)

    def finish(self):
        for name, line, parts in self.captures:
            self.close_capture(name, line, parts)
        self.captures = []
        if self.code:
            self.close_code()
        self.flush()


def unique(problems):
    """Sorted, without repeats. A title reported as a heading is not reported
    again as a sentence on the same line."""
    headings = {(p.path, p.line) for p in problems if p.kind == "heading"}
    seen, kept = set(), []
    for problem in sorted(problems, key=lambda p: p.key()):
        if problem.kind == "claim" and (problem.path, problem.line) in headings:
            continue
        if problem.key() not in seen:
            seen.add(problem.key())
            kept.append(problem)
    return kept


def check_html(text, path="page.html"):
    """Problems in the text of one .html page."""
    checker = PageChecker(path)
    checker.feed(text)
    checker.close()
    checker.finish()
    return unique(checker.problems)


def check_js(text, path="script.js"):
    """Problems in the text of one .js file."""
    return unique(code_problems(text, path, 1, "the script"))


def check_file(path, shown=None):
    shown = shown or path
    with open(path, encoding="utf-8") as handle:
        text = handle.read()
    if path.endswith(".js"):
        return check_js(text, shown)
    return check_html(text, shown)


def find_files(root):
    """Every page and script to check, as paths relative to root."""
    found = []
    for folder, dirs, files in os.walk(root):
        dirs[:] = sorted(d for d in dirs if not d.startswith(".") and d not in SKIP_DIRS)
        for name in sorted(files):
            rel = os.path.relpath(os.path.join(folder, name), root)
            if name.endswith(".html") or (name.endswith(".js") and rel != CONFIG_FILE):
                found.append(rel)
    return found


def check_tree(root=ROOT):
    """(files checked, problems) for every page and script under root."""
    files = find_files(root)
    problems = []
    for rel in files:
        problems.extend(check_file(os.path.join(root, rel), rel))
    return files, problems


def main(argv=None, out=None, root=None):
    argv = sys.argv[1:] if argv is None else argv
    out = out or sys.stdout
    if argv and argv[0] in ("-h", "--help"):
        out.write(__doc__)
        return 0
    if argv:
        files, problems = list(argv), []
        for path in files:
            if not os.path.isfile(path):
                out.write("No such file: %s\n" % path)
                return 2
            problems.extend(check_file(path))
    else:
        files, problems = check_tree(root or ROOT)
    pages = [f for f in files if f.endswith(".html")]
    if not pages and not argv:
        out.write("No .html page found under %s. Nothing was checked.\n" % (root or ROOT))
        return 2
    for problem in problems:
        out.write(str(problem) + "\n")
    if problems:
        bad = len({p.path for p in problems})
        out.write("\nFAILED: %d problem%s in %d of %d files.\n"
                  % (len(problems), "" if len(problems) == 1 else "s", bad, len(files)))
        out.write("A page must not carry a testimonial or review section, a star rating or quoted praise.\n"
                  "We have no customer reviews yet, and we never write any ourselves.\n"
                  "Run: python3 tools/check_pages.py --help\n")
        return 1
    scripts = len(files) - len(pages)
    out.write("OK: %d page%s and %d script%s checked. No testimonial or review section.\n"
              % (len(pages), "" if len(pages) == 1 else "s", scripts, "" if scripts == 1 else "s"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
